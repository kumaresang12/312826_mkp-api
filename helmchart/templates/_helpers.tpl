{{/*
Full release name, max 63 chars.
*/}}
{{- define "helmgen-stream.fullname" -}}
{{- .Release.Name | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{/*
Chart label value: <name>-<version>
*/}}
{{- define "helmgen-stream.chart" -}}
{{- printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{/*
Common labels applied to every resource.
*/}}
{{- define "helmgen-stream.labels" -}}
helm.sh/chart: {{ include "helmgen-stream.chart" . }}
app.kubernetes.io/name: {{ .Chart.Name }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end -}}

{{/*
Selector labels (Deployment selector + pod template).
*/}}
{{- define "helmgen-stream.selectorLabels" -}}
app: {{ include "helmgen-stream.fullname" . }}
app.kubernetes.io/name: imagegenerator-agent
{{- end -}}

{{/*
ServiceAccount name.
*/}}
{{- define "helmgen-stream.serviceAccountName" -}}
{{- .Values.serviceAccount.name | default "forimagegen" -}}
{{- end -}}
