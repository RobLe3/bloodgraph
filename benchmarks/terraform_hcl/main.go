// Report external traversals in our synthetic output expressions, not
// Terraform execution, provider lookups, or deployment validation.
package main

import (
	"fmt"
	"github.com/hashicorp/hcl/v2"
	"github.com/hashicorp/hcl/v2/hclsyntax"
	"os"
	"strings"
)

func main() {
	b, err := os.ReadFile("out.tf")
	if err != nil {
		panic(err)
	}
	f, d := hclsyntax.ParseConfig(b, "out.tf", hcl.Pos{Line: 1, Column: 1})
	if d.HasErrors() {
		panic(d.Error())
	}
	for _, block := range f.Body.(*hclsyntax.Body).Blocks {
		if block.Type != "output" || len(block.Labels) != 1 {
			panic("expected output")
		}
		for _, tr := range block.Body.Attributes["value"].Expr.Variables() {
			parts := []string{tr.RootName()}
			for _, step := range tr[1:] {
				if attr, ok := step.(hcl.TraverseAttr); ok {
					parts = append(parts, attr.Name)
				}
			}
			count := 2
			if parts[0] == "data" {
				count = 3
			}
			fmt.Printf("output.%s %s %d\n", block.Labels[0], strings.Join(parts[:count], "."), tr.SourceRange().Start.Line)
		}
	}
}
