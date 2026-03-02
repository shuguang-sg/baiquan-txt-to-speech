@echo off
set "VENV_DIR=venv"

if not exist %VENV_DIR% (
    echo 正在创建虚拟环境...
    python -m venv %VENV_DIR%
    echo 首次安装依赖...
    .\%VENV_DIR%\Scripts\pip install -r requirements.txt
) else (
    echo 虚拟环境已存在，跳过依赖安装。
    echo 如需更新依赖，请手动运行: .\%VENV_DIR%\Scripts\pip install -r requirements.txt
)

echo 正在启动应用程序...
.\%VENV_DIR%\Scripts\streamlit run app.py
pause
