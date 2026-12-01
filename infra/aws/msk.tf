# Amazon MSK replaces in-cluster Redpanda. The services use the plain Kafka
# protocol inside the VPC; production would use TLS + IAM auth (docs/production.md).

resource "aws_security_group" "msk" {
  count = var.enable_msk ? 1 : 0

  name        = "${var.name}-msk"
  description = "Kafka from EKS nodes only"
  vpc_id      = module.vpc.vpc_id
}

resource "aws_vpc_security_group_ingress_rule" "msk_from_nodes" {
  count = var.enable_msk ? 1 : 0

  security_group_id            = aws_security_group.msk[0].id
  referenced_security_group_id = module.eks.node_security_group_id
  ip_protocol                  = "tcp"
  from_port                    = 9092
  to_port                      = 9092
  description                  = "Kafka plaintext from EKS nodes"
}

resource "aws_msk_cluster" "events" {
  count = var.enable_msk ? 1 : 0

  cluster_name           = "${var.name}-events"
  kafka_version          = "3.8.x"
  number_of_broker_nodes = 2

  broker_node_group_info {
    instance_type   = "kafka.t3.small"
    client_subnets  = slice(module.vpc.private_subnets, 0, 2)
    security_groups = [aws_security_group.msk[0].id]

    storage_info {
      ebs_storage_info {
        volume_size = 10
      }
    }
  }

  encryption_info {
    encryption_in_transit {
      client_broker = "TLS_PLAINTEXT"
      in_cluster    = true
    }
  }
}
