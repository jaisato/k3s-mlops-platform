output "server_ipv4" {
  value = hcloud_server.server.ipv4_address
}

output "agent_ipv4" {
  value = one(hcloud_server.agent[*].ipv4_address)
}

output "server_private_ip" {
  value = var.server_private_ip
}

output "k3s_token" {
  value     = random_password.k3s_token.result
  sensitive = true
}
