{{/*
Return a safe, unique full name for resources.
*/}}
{{- define "helmgen-stream.fullname" -}}
{{- default "helmgen-stream" .Values.fullnameOverride -}}
{{- end -}}
