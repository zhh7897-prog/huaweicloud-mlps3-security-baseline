terraform {
  required_providers {
    huaweicloud = {
      source  = "huaweicloud/huaweicloud"
      version = ">= 1.60.0"
    }
  }
}

variable "region" {
  type    = string
  default = "cn-south-1"
}

provider "huaweicloud" {
  region = var.region
}

resource "huaweicloud_vpc" "prod_mlps3" {
  name = "vpc-prod-mlps3"
  cidr = "10.30.0.0/16"
}

locals {
  subnets = {
    dmz  = { cidr = "10.30.10.0/24", gateway = "10.30.10.1" } # ELB / WAF / NAT Gateway
    app  = { cidr = "10.30.20.0/24", gateway = "10.30.20.1" } # ECS / CCE (no EIP)
    data = { cidr = "10.30.30.0/24", gateway = "10.30.30.1" } # RDS / GaussDB / Redis (internal only)
    ops  = { cidr = "10.30.40.0/24", gateway = "10.30.40.1" } # Cloud Bastion Host (CBH) / DBSS
  }
}

resource "huaweicloud_vpc_subnet" "tiers" {
  for_each   = local.subnets
  name       = "subnet-${each.key}"
  vpc_id     = huaweicloud_vpc.prod_mlps3.id
  cidr       = each.value.cidr
  gateway_ip = each.value.gateway
}

resource "huaweicloud_networking_secgroup" "sg_data" {
  name        = "sg-prod-data-strict"
  description = "MLPS 2.0 Level-3 strict database isolation"
}

resource "huaweicloud_networking_secgroup_rule" "allow_app_mysql" {
  direction         = "ingress"
  ethertype         = "IPv4"
  protocol          = "tcp"
  port_range_min    = 3306
  port_range_max    = 3306
  remote_ip_prefix  = local.subnets.app.cidr
  security_group_id = huaweicloud_networking_secgroup.sg_data.id
}

resource "huaweicloud_networking_secgroup" "sg_app" {
  name        = "sg-prod-app-strict"
  description = "Allow ingress only from DMZ ELB and Ops Bastion"
}

resource "huaweicloud_networking_secgroup_rule" "allow_dmz_http" {
  direction         = "ingress"
  ethertype         = "IPv4"
  protocol          = "tcp"
  port_range_min    = 8080
  port_range_max    = 8080
  remote_ip_prefix  = local.subnets.dmz.cidr
  security_group_id = huaweicloud_networking_secgroup.sg_app.id
}

resource "huaweicloud_networking_secgroup_rule" "allow_ops_ssh" {
  direction         = "ingress"
  ethertype         = "IPv4"
  protocol          = "tcp"
  port_range_min    = 22
  port_range_max    = 22
  remote_ip_prefix  = local.subnets.ops.cidr
  security_group_id = huaweicloud_networking_secgroup.sg_app.id
}
