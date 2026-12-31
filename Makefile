# 開発で使うコマンドを、この Makefile のターゲットにまとめる。make だけを実行すると、一覧が出る。
# pre-commit のフックも、ここのターゲットを呼ぶ（手元と CI で同じコマンドを使うため）。
# 他のリポジトリのフックは、逆に、ここから pre-commit run で動かす。
#
# uv・pre-commit などのツールは flake.nix で管理する（nix develop か direnv で PATH に入る）。

.DEFAULT_GOAL := help

.PHONY: help
help: ## ターゲットの一覧を出す
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

.PHONY: test
test: ## テストをする
	uv run pytest

.PHONY: mutation-test
mutation-test: ## ミューテーションテストをする（コードをわざと壊し、テストが失敗するかを確かめる。結果は uv run mutmut results）
	uv run mutmut run

.PHONY: lint
lint: ## lint をする（ruff。直せるものは直す）
	uv run ruff check --fix

.PHONY: fmt
fmt: ## コードを整形する（ファイルを書き換える）
	uv run ruff format

.PHONY: tf-fmt
tf-fmt: ## Terraform を整形する（ファイルを書き換える）
	terraform fmt -recursive tf

# デプロイ用に init した .terraform があると、-backend=false でもその backend（S3）に接続するので、データの置き場所を分ける
tf-validate: export TF_DATA_DIR := .terraform/validate

.PHONY: tf-validate
tf-validate: ## Terraform を検証する（backend の S3 には接続しない）
	terraform -chdir=tf init -backend=false -input=false >/dev/null
	terraform -chdir=tf validate

.PHONY: tf-layout
tf-layout: ## Terraform のブロックを、決まったファイルに書いているかを検査する
	pre-commit run terraform-file-layout --all-files

.PHONY: secrets
secrets: ## ステージした変更に、秘密情報がないかを検査する
	pre-commit run gitleaks-system --all-files

.PHONY: pre-commit
pre-commit: ## コミットのときの検査を、すべてのファイルにする
	pre-commit run --all-files
