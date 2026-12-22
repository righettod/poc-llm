# Test the POC with a model hosted on https://build.nvidia.com
# See https://build.nvidia.com/models?filters=nimType%3Anim_type_preview
$env:LLM_GATEWAY_URL = "https://integrate.api.nvidia.com/v1"
$env:LLM_GATEWAY_TOKEN = "$env:NVIDIA_BUILD_API_KEY"
$modelName = "moonshotai/kimi-k3.1-pro"
python .\poc.py --model-name "$modelName" --debug --debug-agent
