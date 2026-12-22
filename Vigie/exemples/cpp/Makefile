CXX ?= c++
CXXFLAGS ?= -O2 -Wall -Wextra -Werror -std=c++17
.PHONY: test
test: acquisition
	python3 valider.py

acquisition: acquisition.cpp
	$(CXX) $(CXXFLAGS) $< -o $@
