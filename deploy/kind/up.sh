#!/usr/bin/env bash
# Runs Wazup on a local Kubernetes cluster, at http://localhost:8080
# Run it again after a code change. Remove everything: kind delete cluster --name wazup
set -euo pipefail
cd "$(dirname "$0")/../.."

kind get clusters 2>/dev/null | grep -qx wazup || kind create cluster --config deploy/kind/cluster.yaml
kubectl config use-context kind-wazup

tag=$(date +%Y%m%d%H%M%S)
for app in backend frontend; do
  docker build -t "wazup-$app:$tag" "$app"
  kind load docker-image --name wazup "wazup-$app:$tag"
done

helm upgrade --install envoy-gateway oci://docker.io/envoyproxy/gateway-helm --version v1.10.1 \
  --namespace envoy-gateway-system --create-namespace --wait
kubectl apply -f deploy/kind/gateway.yaml
kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/download/v0.9.1/components.yaml
# kind's kubelets use self-signed certificates
kubectl -n kube-system patch deployment metrics-server --type json --patch \
  '[{"op": "add", "path": "/spec/template/spec/containers/0/args/-", "value": "--kubelet-insecure-tls"}]'

kubectl create namespace wazup --dry-run=client -o yaml | kubectl apply -f -
if ! kubectl -n wazup get secret wazup-secrets >/dev/null 2>&1; then
  {
    grep '^CLOUDINARY_' backend/.env | tr -d "\"'\r"
    for key in SECRET_KEY POSTGRES_PASSWORD RABBITMQ_PASSWORD; do echo "$key=$(openssl rand -hex 24)"; done
  } | kubectl -n wazup create secret generic wazup-secrets --from-env-file=/dev/stdin
fi

helm upgrade --install wazup-data charts/wazup-data --namespace wazup --wait --timeout 5m
helm upgrade --install wazup charts/wazup --namespace wazup --values deploy/kind/values.yaml \
  --set image.tag="$tag" --wait --timeout 5m
kubectl -n wazup get pods -o wide
echo "Open http://localhost:8080"
