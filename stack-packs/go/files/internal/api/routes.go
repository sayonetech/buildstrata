package api

import "github.com/danielgtaylor/huma/v2"

// register adds the operations of /api/v1. Each one is a Go function with typed input and output: Huma validates
// the request against the types, writes the OpenAPI document from them and answers errors as Problems.
//
//	type GetThingInput struct {
//		ID int `path:"id" minimum:"1"`
//	}
//	type GetThingOutput struct {
//		Body struct {
//			ID   int    `json:"id"`
//			Name string `json:"name"`
//		}
//	}
//
//	huma.Get(v1, "/things/{id}", func(ctx context.Context, in *GetThingInput) (*GetThingOutput, error) {
//		return nil, huma.Error404NotFound("No thing with this id.")
//	})
//
// After a change, run `go run ./cmd/openapi > openapi.yaml` and commit the file: a test fails while it is stale.
func register(v1 *huma.Group) {
	_ = v1
}
