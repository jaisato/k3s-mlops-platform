provider "hcloud" {}

resource "hcloud_ssh_key" "admin" {
  name       = "k3s-mlops"
  public_key = var.ssh_public_key
}

resource "random_password" "k3s_token" {
  length  = 48
  special = false
}

resource "hcloud_network" "mlops" {
  name     = "k3s-mlops"
  ip_range = var.network_cidr
}

resource "hcloud_network_subnet" "nodes" {
  network_id   = hcloud_network.mlops.id
  type         = "cloud"
  network_zone = "eu-central"
  ip_range     = var.subnet_cidr
}

resource "hcloud_firewall" "public" {
  name = "k3s-mlops"
  rule {
    direction  = "in"
    protocol   = "tcp"
    port       = "22"
    source_ips = var.admin_cidrs
  }
  rule {
    direction  = "in"
    protocol   = "tcp"
    port       = "6443"
    source_ips = var.admin_cidrs
  }
  rule {
    direction  = "in"
    protocol   = "tcp"
    port       = "80"
    source_ips = ["0.0.0.0/0", "::/0"]
  }
  rule {
    direction  = "in"
    protocol   = "tcp"
    port       = "443"
    source_ips = ["0.0.0.0/0", "::/0"]
  }
}

resource "hcloud_server" "server" {
  name         = "k3s-server"
  image        = "ubuntu-24.04"
  server_type  = var.server_type
  location     = var.location
  ssh_keys     = [hcloud_ssh_key.admin.id]
  firewall_ids = [hcloud_firewall.public.id]
  user_data = templatefile("${path.module}/../cloud-init/server.yaml.tftpl", {
    ssh_public_key = var.ssh_public_key
    private_ip     = var.server_private_ip
    k3s_version    = var.k3s_version
    k3s_token      = random_password.k3s_token.result
  })
  public_net {
    ipv4_enabled = true
    ipv6_enabled = true
  }
}

resource "hcloud_server_network" "server" {
  server_id  = hcloud_server.server.id
  network_id = hcloud_network.mlops.id
  ip         = var.server_private_ip
}

resource "hcloud_server" "agent" {
  count        = var.agent_count
  name         = "k3s-agent"
  image        = "ubuntu-24.04"
  server_type  = var.server_type
  location     = var.location
  ssh_keys     = [hcloud_ssh_key.admin.id]
  firewall_ids = [hcloud_firewall.public.id]
  user_data = templatefile("${path.module}/../cloud-init/agent.yaml.tftpl", {
    ssh_public_key = var.ssh_public_key
    private_ip     = var.agent_private_ip
    server_ip      = var.server_private_ip
    k3s_version    = var.k3s_version
    k3s_token      = random_password.k3s_token.result
  })
  public_net {
    ipv4_enabled = true
    ipv6_enabled = true
  }
  depends_on = [hcloud_server_network.server]
}

resource "hcloud_server_network" "agent" {
  count      = var.agent_count
  server_id  = hcloud_server.agent[count.index].id
  network_id = hcloud_network.mlops.id
  ip         = var.agent_private_ip
}
