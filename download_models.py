# 模型配置
MODELS_CONFIG = [
    "iic/speech_seaco_paraformer_large_asr_nat-zh-cn-16k-common-vocab8404-pytorch",
    "iic/speech_fsmn_vad_zh-cn-16k-common-pytorch",
    "iic/punc_ct-transformer_zh-cn-common-vocab272727-pytorch"
]

# 模型下载
import os
from modelscope import snapshot_download

# 检查并创建models目录
models_dir = "./models"
if not os.path.exists(models_dir):
    os.makedirs(models_dir)
    print(f"创建目录: {models_dir}")

for model_id in MODELS_CONFIG:
    model_dir = snapshot_download(model_id, cache_dir=models_dir)
    print(f"模型下载完成: {model_dir}")
