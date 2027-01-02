output "tag" { value = local.prefix }
output "src" { value = data.example_item.main.id }
output "dst" { value = example_item.main.id }
output "id" { value = module.worker.id }
output "list" { value = [for local in local.rows : local.prefix] }
output "keys" { value = { for key, example_item in local.rows : key => example_item.main } }
output "region" { value = var.region }
output "pair" { value = [local.prefix, local.prefix] }
output "text" { value = "%{ for local in local.rows }${local.prefix}%{ endfor }" }
output "nested" { value = [for var in local.rows : [for x in local.rows : var.region]] }
