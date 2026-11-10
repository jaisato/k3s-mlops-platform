variable "location" {
  type    = string
  default = "nbg1"
}

variable "server_type" {
  type        = string
  description = "Tipo ARM de 4 GB. No subir de tipo sin actualizar docs/cost.md."
  default     = "cax11"
}

variable "agent_count" {
  type    = number
  default = 1
  validation {
    condition     = var.agent_count >= 0 && var.agent_count <= 1
    error_message = "Como mucho un agent: dos nodos es el tope del presupuesto."
  }
}

variable "admin_cidrs" {
  type        = list(string)
  description = "Quien puede abrir SSH y el API de Kubernetes. 0.0.0.0/0 queda rechazado."
  validation {
    condition = length(var.admin_cidrs) > 0 && alltrue([
      for cidr in var.admin_cidrs : cidr != "0.0.0.0/0" && cidr != "::/0"
    ])
    error_message = "Hace falta al menos un CIDR de administracion, y 0.0.0.0/0 esta rechazado."
  }
}

variable "ssh_public_key" {
  type        = string
  description = "Clave publica ed25519. No pongas la privada."
}

variable "k3s_version" {
  type    = string
  default = "v1.31.4+k3s1"
}

variable "network_cidr" {
  type    = string
  default = "10.0.0.0/16"
}

variable "subnet_cidr" {
  type    = string
  default = "10.0.1.0/24"
}

variable "server_private_ip" {
  type    = string
  default = "10.0.1.10"
}

variable "agent_private_ip" {
  type    = string
  default = "10.0.1.11"
}
