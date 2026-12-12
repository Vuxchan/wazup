{{/* Shared by every pod of this chart */}}
{{- define "wazup.pod" -}}
automountServiceAccountToken: false
enableServiceLinks: false
securityContext:
  runAsNonRoot: true
  seccompProfile: { type: RuntimeDefault }
volumes:
  - name: tmp
    emptyDir: {}
{{- end }}

{{- define "wazup.container" -}}
securityContext:
  allowPrivilegeEscalation: false
  readOnlyRootFilesystem: true
  capabilities: { drop: [ALL] }
volumeMounts:
  - { name: tmp, mountPath: /tmp }
{{- end }}

{{/* A container of the backend image. Used by the web server, the migration and the
cleanup. The settings are inline rather than in a ConfigMap: the migration runs before
any other object exists, and a changed value restarts the pods by itself. */}}
{{- define "wazup.backendContainer" -}}
image: {{ .Values.image.registry }}wazup-backend:{{ required "image.tag is required" .Values.image.tag }}
env:
  - { name: PROJECT_NAME, value: Wazup }
  - { name: FRONTEND_HOST, value: "https://{{ .Values.host }}" }
  - { name: POSTGRES_SERVER, value: postgres }
  - { name: POSTGRES_USER, value: postgres }
  - { name: POSTGRES_DB, value: wazup }
  # No TLS inside the cluster: the NetworkPolicy only lets the backend reach PostgreSQL
  - { name: POSTGRES_SSLMODE, value: disable }
  {{- range list "SECRET_KEY" "POSTGRES_PASSWORD" "RABBITMQ_PASSWORD" "CLOUDINARY_CLOUD_NAME" "CLOUDINARY_API_KEY" "CLOUDINARY_API_SECRET" }}
  - name: {{ . }}
    valueFrom: { secretKeyRef: { name: {{ $.Values.secretName }}, key: {{ . }} } }
  {{- end }}
  - { name: RABBITMQ_URL, value: "amqp://wazup:$(RABBITMQ_PASSWORD)@rabbitmq:5672/" }
{{ include "wazup.container" . }}
{{- end }}
