.PHONY: install dev test data run docker
install:
	python -m pip install -r requirements-dev.txt
test:
	python -m pytest -q
run:
	python -m anoi
dev:
	ANOI_ENV=development ANOI_CORS_ORIGINS="*" python -m anoi
data:  ## regenera data/processed a partir de data/raw (ver README)
	python scripts/build_dataset.py \
	  --locais data/raw/Flare-Volume-Estimates-by-individual-Flare-Location-2012-2025.xlsx \
	  --paises data/raw/Flare-volume-and-intensity-estimates-2012-2025.xlsx \
	  --eog data/raw/annual_flare_site_records.csv
docker:
	docker build -t anoi-api .
