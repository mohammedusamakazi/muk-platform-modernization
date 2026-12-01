output "region" {
  description = "AWS region."
  value       = var.region
}

output "cluster_name" {
  description = "EKS cluster name."
  value       = module.eks.cluster_name
}

output "configure_kubectl" {
  description = "Command that points kubectl at the new cluster."
  value       = "aws eks update-kubeconfig --region ${var.region} --name ${module.eks.cluster_name}"
}

output "rds_endpoint" {
  description = "Hostname of the PostgreSQL instance."
  value       = var.enable_rds ? aws_db_instance.services[0].address : null
}

output "rds_master_secret_arn" {
  description = "Secrets Manager ARN holding the RDS master credentials."
  value       = var.enable_rds ? aws_db_instance.services[0].master_user_secret[0].secret_arn : null
}

output "msk_bootstrap_brokers" {
  description = "Plaintext Kafka bootstrap brokers (inside the VPC)."
  value       = var.enable_msk ? aws_msk_cluster.events[0].bootstrap_brokers : null
}
