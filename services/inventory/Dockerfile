FROM golang:1.26.11-trixie AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /out/inventory ./cmd/inventory

FROM gcr.io/distroless/static-debian12:nonroot
COPY --from=build /out/inventory /inventory
USER 65532:65532 # distroless "nonroot"; numeric so Kubernetes can enforce runAsNonRoot
EXPOSE 8080
ENTRYPOINT ["/inventory"]
