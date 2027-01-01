// Parse individual unchanged blocks to distinguish local errors from
// unrelated diagnostics elsewhere in the parser stress inputs.
package main

import (
	"bytes"
	"fmt"
	"os"
	"path/filepath"

	"github.com/hashicorp/hcl/v2"
	"github.com/hashicorp/hcl/v2/hclsyntax"
)

func check(file string, first, last int, expected string) {
	content, err := os.ReadFile(filepath.Join(os.Args[1], file))
	if err != nil {
		panic(err)
	}
	lines := bytes.SplitAfter(content, []byte("\n"))
	fragment := bytes.Join(lines[first-1:last], nil)
	parsed, diag := hclsyntax.ParseConfig(fragment, file, hcl.Pos{Line: first, Column: 1})
	var result string
	if diag.HasErrors() {
		result = diag[0].Summary
	} else {
		blocks := parsed.Body.(*hclsyntax.Body).Blocks
		if len(blocks) != 1 || blocks[0].Type != "provider" {
			panic("expected one provider")
		}
		b := blocks[0]
		result = "provider." + b.Labels[0]
		if a := b.Body.Attributes["alias"]; a != nil {
			val, d := a.Expr.Value(nil)
			if d.HasErrors() {
				result = d[0].Summary
			} else {
				result += "." + val.AsString()
			}
		}
	}
	fmt.Printf("%s:%d-%d %s\n", file, first, last, result)
	if result != expected {
		panic("expected " + expected)
	}
}

func main() {
	check("torture.tf", 14, 16, "provider.aws")
	check("torture.tf", 18, 21, "provider.aws.east")
	check("broken-shapes.tf", 7, 10, "provider.aws.east")
	check("torture.tf", 23, 26, "Attribute redefined")
	check("torture.tf", 108, 112, "Attribute redefined")
	check("torture.tf", 28, 30, "Variables not allowed")
	check("broken-shapes.tf", 12, 15, "Invalid expression")
}
