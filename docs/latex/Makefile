# Kompilácia technického opisu.
# Obrázky: export z docs/diagrams/projekt.drawio do figures/ (pozri figures/README.md).

MAIN = riadiaci-system-ejektorove-chladenie

.PHONY: pdf clean

pdf:
	pdflatex -interaction=nonstopmode $(MAIN).tex
	pdflatex -interaction=nonstopmode $(MAIN).tex

clean:
	rm -f $(MAIN).aux $(MAIN).log $(MAIN).out $(MAIN).toc $(MAIN).pdf
