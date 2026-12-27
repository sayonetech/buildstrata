// Command openapi prints the API's OpenAPI document as YAML: go run ./cmd/openapi > openapi.yaml
package main

import (
	"fmt"
	"os"

	"app/internal/api"
)

func main() {
	doc, err := api.OpenAPI().YAML()
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	if _, err := os.Stdout.Write(doc); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
