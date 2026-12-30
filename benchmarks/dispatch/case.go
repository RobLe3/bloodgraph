package probe

type Blue struct{}
type Red struct{}
func (b Blue) Color() int { return 1 }
func (r Red) Color() int { return 2 }
func Paint(b Blue) int { return b.Color() }
