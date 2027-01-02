variable "region" { default = "example" }
locals {
  prefix = "example"
  rows   = [{prefix = "other", main = 1, region = "another"}]
}
data "example_item" "main" {}
resource "example_item" "main" {}
module "worker" { source = "./leaf" }
