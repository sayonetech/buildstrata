# A16: DNS and the certificate. TODO: once the team owns the domain, set var.domain_name and uncomment these.
# The certificate then goes on the HTTPS listener or the API's custom domain.
#
# resource "aws_route53_zone" "main" {
#   name = var.domain_name
# }
#
# resource "aws_acm_certificate" "app" {
#   domain_name       = var.domain_name
#   validation_method = "DNS"
#   lifecycle {
#     create_before_destroy = true
#   }
# }
