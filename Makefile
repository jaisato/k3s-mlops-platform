.PHONY: test lint budget manifests secrets cluster local-up e2e

PYTHON ?= python3
OVERLAY ?= platform/overlays/local

test:
	$(PYTHON) -m pytest

lint:
	ruff check src tests scripts

budget:
	$(PYTHON) scripts/check_budget.py

e2e: test budget

manifests:
	kustomize build platform/overlays/local >/tmp/k3s-mlops-local.yaml
	kustomize build platform/overlays/hetzner >/tmp/k3s-mlops-hetzner.yaml

secrets:
	kubectl create namespace mlops --dry-run=client -o yaml | kubectl apply -f -
	kubectl -n mlops create secret generic platform-secrets \
	  --from-literal=churn-admin-token="$$(openssl rand -hex 32)" \
	  --from-literal=glitchtip-db-password="$$(openssl rand -hex 24)" \
	  --from-literal=glitchtip-secret-key="$$(openssl rand -hex 32)" \
	  --from-literal=postgres-superuser-password="$$(openssl rand -hex 24)" \
	  --from-literal=s3-access-key=mlops \
	  --from-literal=s3-secret-key="$$(openssl rand -hex 24)" \
	  --from-literal=s3-bucket=mlops-landing \
	  --from-literal=s3-endpoint=http://s3mock.mlops.svc:9090 \
	  --dry-run=client -o yaml | kubectl apply -f -
	kubectl -n mlops create secret generic glitchtip-app \
	  --from-literal=username=glitchtip \
	  --from-literal=password="$$(kubectl -n mlops get secret platform-secrets -o jsonpath='{.data.glitchtip-db-password}' | base64 -d)" \
	  --dry-run=client -o yaml | kubectl apply -f -

K3D_HTTP_PORT ?= 8080
K3D_HTTPS_PORT ?= 8443

cluster:
	k3d cluster create mlops --agents 1 \
	  --port $(K3D_HTTP_PORT):80@loadbalancer --port $(K3D_HTTPS_PORT):443@loadbalancer \
	  --k3s-arg '--disable=traefik@server:*'
	kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/controller-v1.12.1/deploy/static/provider/cloud/deploy.yaml
	kubectl label node k3d-mlops-server-0 node-role.kubernetes.io/control-plane=true --overwrite

local-up: secrets
	kubectl apply -k $(OVERLAY)

compose-up:
	docker compose up -d --build

compose-demo:
	bash scripts/compose-demo.sh

compose-down:
	docker compose --profile tools down

sample:
	$(PYTHON) -m drift_watcher.sample --out /tmp/champion.csv --rows 200 --shift 0
	$(PYTHON) -m drift_watcher.sample --out /tmp/shifted.csv --rows 200 --shift 1.5 --seed 42
