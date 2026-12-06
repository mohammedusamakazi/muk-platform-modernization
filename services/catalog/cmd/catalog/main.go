// Command catalog is the MUK catalog service.
//
//	catalog serve     # HTTP API on :8080 (default)
//	catalog seed      # load the snapshot into an empty database (fresh environments)
//	catalog backfill  # one-time copy of products from the monolith database
package main

import (
	"context"
	"errors"
	"fmt"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/mohammedusamakazi/muk-platform-modernization/services/catalog/internal/api"
	"github.com/mohammedusamakazi/muk-platform-modernization/services/catalog/internal/backfill"
	"github.com/mohammedusamakazi/muk-platform-modernization/services/catalog/internal/platform"
	"github.com/mohammedusamakazi/muk-platform-modernization/services/catalog/internal/seed"
	"github.com/mohammedusamakazi/muk-platform-modernization/services/catalog/internal/store"
)

const service = "catalog"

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
			slog.Info("seed complete", "products", n)
		}
		return err
	case "backfill":
		n, err := backfill.Run(ctx, mustEnv("SOURCE_DATABASE_URL"), st)
		if err == nil {
			slog.Info("backfill complete", "products", n)
		}
		return err
	default:
		return fmt.Errorf("unknown command %q (want serve, seed or backfill)", command)
	}
}

func serve(ctx context.Context, st *store.Store) error {
	shutdownTracing, err := platform.SetupTracing(ctx, service)
	if err != nil {
		return err
	}
	defer func() { _ = shutdownTracing(context.Background()) }()

	fault, err := platform.FaultFromEnv()
	if err != nil {
		return err
	}
	if fault.Rate() > 0 {
		slog.Warn("fault injection is ON", "error_rate", fault.Rate())
	}

	mux := http.NewServeMux()
	platform.RegisterOps(mux)
	api.Routes(mux, st)

	srv := &http.Server{
		Addr:              ":8080",
		Handler:           platform.Wrap(service, mux, fault),
		ReadHeaderTimeout: 5 * time.Second,
	}
	go func() {
		<-ctx.Done()
		shutdownCtx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
		defer cancel()
		_ = srv.Shutdown(shutdownCtx)
	}()
	slog.Info("listening", "addr", srv.Addr)
	if err := srv.ListenAndServe(); !errors.Is(err, http.ErrServerClosed) {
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
