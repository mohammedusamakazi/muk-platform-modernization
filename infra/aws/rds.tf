# One PostgreSQL instance holding one database per service. Ownership stays
# per service (separate databases and credentials); see ADR 0004 for when to
# split into separate instances.

resource "aws_db_subnet_group" "services" {
  count = var.enable_rds ? 1 : 0

  name       = "${var.name}-services"
  subnet_ids = module.vpc.private_subnets
}

resource "aws_security_group" "rds" {
  count = var.enable_rds ? 1 : 0

  name        = "${var.name}-rds"
  description = "PostgreSQL from EKS nodes only"
  vpc_id      = module.vpc.vpc_id
}

resource "aws_vpc_security_group_ingress_rule" "rds_from_nodes" {
  count = var.enable_rds ? 1 : 0

  security_group_id            = aws_security_group.rds[0].id
  referenced_security_group_id = module.eks.node_security_group_id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
  description                  = "PostgreSQL from EKS nodes"
}

resource "aws_db_instance" "services" {
  count = var.enable_rds ? 1 : 0

  identifier     = "${var.name}-services"
  engine         = "postgres"
  engine_version = "16"
  instance_class = "db.t4g.micro"

  allocated_storage = 20
  storage_type      = "gp3"
  storage_encrypted = true

  username                    = "northwind_admin"
  manage_master_user_password = true # stored in Secrets Manager, never in state as plain text

  db_subnet_group_name   = aws_db_subnet_group.services[0].name
  vpc_security_group_ids = [aws_security_group.rds[0].id]
  publicly_accessible    = false

  backup_retention_period    = 1
  auto_minor_version_upgrade = true
  deletion_protection        = false # demo environment: `terraform destroy` must work
  skip_final_snapshot        = true
}
