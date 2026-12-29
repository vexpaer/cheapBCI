CC ?= gcc
CFLAGS = -std=c11 -O2 -Wall -Wextra -Werror -pedantic -fsanitize=address,undefined \
         -I../components/ads1299_stack/include
LDFLAGS = -lm -fsanitize=address,undefined

SRCS = test_ads1299_stack.c \
       ../components/ads1299_stack/src/ads1299_stack.c \
       ../components/ads1299_stack/src/cheapbci_protocol.c

TARGET = build/test_ads1299_stack

all: $(TARGET)

$(TARGET): $(SRCS)
	@mkdir -p build
	$(CC) $(CFLAGS) $(SRCS) -o $(TARGET) $(LDFLAGS)

test: $(TARGET)
	./$(TARGET) build/golden_packets.bin

clean:
	rm -rf build

.PHONY: all test clean
