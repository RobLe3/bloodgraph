// Check explicit provider addresses without loading providers or child modules.
package main

import (
	"fmt"
	"os"
	"strings"

	"github.com/hashicorp/hcl/v2"
	"github.com/hashicorp/hcl/v2/hclsyntax"
)

func blocks(path string) hclsyntax.Blocks {
	b, err := os.ReadFile(path)
	if err != nil {
		panic(err)
	}
	f, d := hclsyntax.ParseConfig(b, path, hcl.Pos{Line: 1, Column: 1})
	if d.HasErrors() {
		panic(d.Error())
	}
	return f.Body.(*hclsyntax.Body).Blocks
}

func address(expr hcl.Expression) string {
	tr, d := hcl.AbsTraversalForExpr(expr)
	if d.HasErrors() || len(tr) < 1 || len(tr) > 2 {
		panic("expected a direct provider traversal")
	}
	result := tr.RootName()
	if len(tr) == 2 {
		result += "." + tr[1].(hcl.TraverseAttr).Name
	}
	return result
}

func main() {
	configs := map[string]bool{}
	for _, block := range blocks("defs.tf") {
		if block.Type != "provider" {
			panic("not a provider declaration")
		}
		name := block.Labels[0]
		if attr := block.Body.Attributes["alias"]; attr != nil {
			value, d := attr.Expr.Value(nil)
			if d.HasErrors() || !hclsyntax.ValidIdentifier(value.AsString()) {
				panic("invalid provider alias")
			}
			name += "." + value.AsString()
		}
		if configs[name] {
			panic("conflicting provider")
		}
		configs[name] = true
	}
	for _, block := range blocks("use.tf") {
		src := strings.Join(block.Labels, ".")
		if block.Type != "resource" {
			src = block.Type + "." + src
		}
		emit := func(expr hcl.Expression, line int) {
			target := address(expr)
			if !configs[target] {
				panic("missing provider")
			}
			fmt.Printf("%s provider.%s %d\n", src, target, line)
		}
		if block.Type == "module" {
			pairs, d := hcl.ExprMap(block.Body.Attributes["providers"].Expr)
			if d.HasErrors() {
				panic(d.Error())
			}
			seen := map[string]bool{}
			for _, pair := range pairs {
				key := address(pair.Key)
				if seen[key] {
					panic("duplicate child slot")
				}
				seen[key] = true
				emit(pair.Value, pair.Key.Range().Start.Line)
			}
		} else {
			attr := block.Body.Attributes["provider"]
			emit(attr.Expr, attr.Range().Start.Line)
		}
	}
}
