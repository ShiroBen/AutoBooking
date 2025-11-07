"""
工具函数模块
"""
import os
from pathlib import Path

def ensure_directories():
    """确保必要的目录存在"""
    directories = [
        'logs',
        'screenshots',
        'browser_data'
    ]
    
    for directory in directories:
        Path(directory).mkdir(parents=True, exist_ok=True)

def check_config():
    """检查配置文件是否存在"""
    if not Path('config.yaml').exists():
        if Path('config.example.yaml').exists():
            print("警告: config.yaml 不存在，请复制 config.example.yaml 并重命名为 config.yaml")
            print("然后根据实际情况修改配置")
            return False
        else:
            print("错误: 配置文件不存在")
            return False
    return True

