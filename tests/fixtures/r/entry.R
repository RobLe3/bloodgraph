bill <- new.env()
sys.source("lib/billing.R", envir = bill)
other <- base::new.env()
base::sys.source(envir = other, file = "./backup.R")
charge <- function(x) bill$tax(x)
duplicate <- function() bill$total() + bill$total()
fallback <- function() other[["tax"]](2)
value <- function() bill$tax
hidden <- function(bill) bill$total()
shadow <- function() { bill <- other; bill$total() }
partial <- function() bill$tot
quoted <- function() quote(bill$total())
