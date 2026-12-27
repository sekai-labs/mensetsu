{{- define "mensetsu.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{- define "mensetsu.fullname" -}}
{{- if .Values.fullnameOverride }}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- $name := default .Chart.Name .Values.nameOverride }}
{{- if contains $name .Release.Name }}
{{- .Release.Name | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" }}
{{- end }}
{{- end }}
{{- end }}

{{- define "mensetsu.chart" -}}
{{- printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{- define "mensetsu.labels" -}}
helm.sh/chart: {{ include "mensetsu.chart" . }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
app.kubernetes.io/part-of: {{ include "mensetsu.name" . }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
{{- end }}

{{- define "mensetsu.componentLabels" -}}
{{ include "mensetsu.labels" .root }}
app.kubernetes.io/name: {{ include "mensetsu.name" .root }}
app.kubernetes.io/instance: {{ .root.Release.Name }}
app.kubernetes.io/component: {{ .component }}
{{- end }}

{{- define "mensetsu.componentSelector" -}}
app.kubernetes.io/name: {{ include "mensetsu.name" .root }}
app.kubernetes.io/instance: {{ .root.Release.Name }}
app.kubernetes.io/component: {{ .component }}
{{- end }}

{{- define "mensetsu.secretName" -}}
{{- if .Values.secrets.existingSecret }}
{{- .Values.secrets.existingSecret }}
{{- else }}
{{- printf "%s-secrets" (include "mensetsu.fullname" .) }}
{{- end }}
{{- end }}

{{- define "mensetsu.imageTag" -}}
{{- if .serviceTag }}
{{- .serviceTag }}
{{- else if .root.Values.global.imageTag }}
{{- .root.Values.global.imageTag }}
{{- else }}
{{- printf "v%s" (.root.Chart.AppVersion | trimPrefix "v") }}
{{- end }}
{{- end }}
