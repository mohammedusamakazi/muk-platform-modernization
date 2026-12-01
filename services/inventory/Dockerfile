FROM golang:1.26.11-trixie AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /out/inventory ./cmd/inventory

FROM gcr.io/distroless/static-debian12:nonroot
COPY --from=build /out/inventory /inventory
# distroless "nonroot" user, as a numeric UID so Kubernetes can enforce runAsNonRoot
USER 65532:65532
EXPOSE 8080
ENTRYPOINT ["/inventory"]
