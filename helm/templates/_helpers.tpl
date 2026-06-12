{{/*
Generate a full name using the release name and chart name
*/}}
{{- define "codecompliance.fullname" -}}
{{- printf "%s-%s" .Release.Name .Chart.Name | trunc 63 | trimSuffix "-" -}}
{{- end }}

{{/*
Generate chart name
*/}}
{{- define "codecompliance.name" -}}
{{- .Chart.Name -}}
{{- end }}

