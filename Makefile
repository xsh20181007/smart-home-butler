.PHONY: init run test clean

# 初始化：安装依赖 + 建库
init:
	pip install -r requirements.txt
	python -m scripts.init_db
	@echo "✅ 初始化完成"

# 启动服务
run:
	python main.py

# 设备发现
discover:
	python -m scripts.discovery

# 运行测试
test:
	python -m pytest tests/ -v --tb=short

# 清理数据
clean:
	rm -f data/*.db data/*.log
	@echo "✅ 数据已清理"

# 开发模式（热重载）
dev:
	uvicorn web.app:app --reload --host 0.0.0.0 --port 8080
