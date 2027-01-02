resource "example_item" "record" { provider = example.east }
data "example_item" "shared" { provider = example }
module "app" {
  source = "./child"
  providers = {
    example = example.west
    example.replica = example.east
    example.mirror = example.east
  }
}
