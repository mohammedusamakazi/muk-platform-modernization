variable "region" {
  description = "AWS region to deploy into."
  type        = string
  default     = "ap-south-1"
}

variable "name" {
  description = "Name prefix for every resource."
  type        = string
  default     = "northwind"
}

variable "kubernetes_version" {
  description = "EKS control plane version."
  type        = string
  default     = "1.34"
}

variable "node_instance_types" {
  description = "Instance types for the managed node group."
  type        = list(string)
  default     = ["t3.large"]
}

variable "enable_rds" {
  description = "Create an RDS PostgreSQL instance for the service databases (replaces CloudNativePG)."
  type        = bool
  default     = true
}

variable "enable_msk" {
  description = "Create an Amazon MSK cluster (replaces in-cluster Redpanda)."
  type        = bool
  default     = true
}
