// Verify the block boundaries and traversal owner in the two damaged
// inputs without modifying the source or evaluating configuration.
package main

import (
	"fmt"
	"os"

	"github.com/hashicorp/hcl/v2"
	"github.com/hashicorp/hcl/v2/hclsyntax"
)

func check(file string, resource, end, output int, typ, name, label string) {
	src, err := os.ReadFile(file)
	if err != nil {
		panic(err)
	}
	f, d := hclsyntax.ParseConfig(src, file, hcl.Pos{Line: 1, Column: 1})
	if !d.HasErrors() || len(d) != 1 || d[0].Subject.Start.Line != resource+1 {
		panic("expected a single diagnostic on the damaged attribute")
	}
	blocks := f.Body.(*hclsyntax.Body).Blocks
	r, o := blocks[len(blocks)-2], blocks[len(blocks)-1]
	if r.Type != "resource" || r.Labels[0] != typ || r.Labels[1] != name || r.Range().Start.Line != resource || r.Range().End.Line != end || o.Type != "output" || o.Labels[0] != label || o.Range().Start.Line != output || o.Range().End.Line != output+2 {
		panic("unexpected block identity or extent")
	}
	v := o.Body.Attributes["value"].Expr.Variables()
	if len(v) != 1 || v[0].RootName() != typ || v[0][1].(hcl.TraverseAttr).Name != name || v[0].SourceRange().Start.Line != output+1 {
		panic("unexpected traversal")
	}
	fmt.Printf("%s: %s; output.%s:%d -> %s.%s:%d-%d\n", file, d[0].Summary, label, output+1, typ, name, resource, end)
}

func main() {
	check(os.Args[1], 1, 6, 8, "example_item", "record", "size")
	check(os.Args[2], 6, 11, 13, "aws_s3_bucket", "b", "größe")
}
