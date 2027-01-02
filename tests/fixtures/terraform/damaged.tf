resource "example_item" "record" {
  label = "🦊" ]
  tags = {
    Label = "example"
  }
}

output "size" {
  value = example_item.record.size
}
