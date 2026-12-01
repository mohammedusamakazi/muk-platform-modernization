// Command inventory is the Northwind inventory service.
//
//	inventory serve     # HTTP API on :8080 + outbox relay + orders.events consumer (default)
//	inventory seed      # load the snapshot into an empty database (fresh environments)
//	inventory backfill  # one-time copy of stock levels from the monolith database
package main

import (
	"context"
	"errors"
	"fmt"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"strings"
	"sync"
	"syscall"
	"time"

	"github.com/twmb/franz-go/pkg/kgo"

	"github.com/mohammedusamakazi/northwind-platform-modernization/services/inventory/internal/api"
	"github.com/mohammedusamakazi/northwind-platform-modernization/services/inventory/internal/backfill"
	"github.com/mohammedusamakazi/northwind-platform-modernization/services/inventory/internal/messaging"
	"github.com/mohammedusamakazi/northwind-platform-modernization/services/inventory/internal/platform"
	"github.com/mohammedusamakazi/northwind-platform-modernization/services/inventory/internal/saga"
	"github.com/mohammedusamakazi/northwind-platform-modernization/services/inventory/internal/seed"
	"github.com/mohammedusamakazi/northwind-platform-modernization/services/inventory/internal/store"
)

const service = "inventory"

func main() {
	slog.SetDefault(slog.New(slog.NewJSONHandler(os.Stdout, nil)).With("service", service))
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	command := "serve"
	if len(os.Args) > 1 {
		command = os.Args[1]
	}
	if err := run(ctx, command); err != nil {
		slog.Error("exiting", "err", err)
		os.Exit(1)
	}
}

func run(ctx context.Context, command string) error {
	st, err := store.Open(ctx, mustEnv("DATABASE_URL"))
	if err != nil {
		return err
	}
	defer st.Close()
	if err := st.Migrate(ctx); err != nil {
		return err
	}

	switch command {
	case "serve":
		return serve(ctx, st)
	case "seed":
		n, err := seed.Run(ctx, st)
		if err == nil {
			slog.Info("seed complete", "skus", n)
		}
		return err
	case "backfill":
		n, err := backfill.Run(ctx, mustEnv("SOURCE_DATABASE_URL"), st)
		if err == nil {
			slog.Info("backfill complete", "skus", n)
		}
		return err
	default:
		return fmt.Errorf("unknown command %q (want serve, seed or backfill)", command)
	}
}

func serve(ctx context.Context, st *store.Store) error {
	ctx, cancel := context.WithCancel(ctx)
	defer cancel()

	shutdownTracing, err := platform.SetupTracing(ctx, service)
	if err != nil {
		return err
	}
	defer func() { _ = shutdownTracing(context.Background()) }()

	brokers := strings.Split(mustEnv("KAFKA_BOOTSTRAP_SERVERS"), ",")
	producer, err := kgo.NewClient(kgo.SeedBrokers(brokers...))
	if err != nil {
		return err
	}
	defer producer.Close()
	consumerClient, err := kgo.NewClient(
		kgo.SeedBrokers(brokers...),
		kgo.ConsumerGroup("inventory"),
		kgo.ConsumeTopics(messaging.OrdersTopic),
		kgo.ConsumeResetOffset(kgo.NewOffset().AtStart()),
		kgo.DisableAutoCommit(),
		kgo.MetadataMaxAge(10*time.Second),
	)
	if err != nil {
		return err
	}
	defer consumerClient.Close()

	relay := &messaging.Relay{Pool: st.Pool(), Client: producer, Service: service}
	consumer := &messaging.Consumer{
		Pool: st.Pool(), Client: consumerClient, Handlers: saga.Handlers(), Service: service,
	}

	mux := http.NewServeMux()
	platform.RegisterOps(mux)
	api.Routes(mux, st)
	srv := &http.Server{
		Addr:              ":8080",
		Handler:           platform.Wrap(service, mux),
		ReadHeaderTimeout: 5 * time.Second,
	}

	var workers sync.WaitGroup
	workers.Go(func() { relay.Run(ctx) })
	workers.Go(func() { consumer.Run(ctx) })
	go func() {
		<-ctx.Done()
		shutdownCtx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
		defer cancel()
		_ = srv.Shutdown(shutdownCtx)
	}()

	slog.Info("listening", "addr", srv.Addr)
	err = srv.ListenAndServe()
	cancel() // stop the relay and consumer if the server exits on its own
	workers.Wait()
	if !errors.Is(err, http.ErrServerClosed) {
		return err
	}
	return nil
}

func mustEnv(key string) string {
	value := os.Getenv(key)
	if value == "" {
		slog.Error("missing required environment variable", "key", key)
		os.Exit(2)
	}
	return value
}
