# 模型配置
MODELS_CONFIG = [
    "iic/speech_seaco_paraformer_large_asr_nat-zh-cn-16k-common-vocab8404-pytorch",
    "iic/speech_fsmn_vad_zh-cn-16k-common-pytorch",
    "iic/punc_ct-transformer_zh-cn-common-vocab272727-pytorch"
]
#模型下载
from modelscope import snapshot_download

for model_id in MODELS_CONFIG:
    model_dir = snapshot_download(model_id, cache_dir="./models")
    print(f"模型下载完成: {model_dir}")
