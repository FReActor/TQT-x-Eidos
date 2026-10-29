STAGES = universe filings text classify merge prices align car placebo
PY = cd src && python -m biotech_es

.PHONY: all test $(STAGES) validate
all: $(STAGES)
$(STAGES) validate:
	$(PY).$@
test:
	pytest
