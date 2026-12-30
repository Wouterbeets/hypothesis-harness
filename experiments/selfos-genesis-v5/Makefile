CC := cc
LD := ld
OBJCOPY := objcopy

HOST_CFLAGS  := -std=gnu11 -Wall -Wextra -Werror -O2
GUEST_CFLAGS := -std=gnu11 -Wall -Wextra -Werror -O2 -ffreestanding -fno-stack-protector \
                -fno-pie -mno-red-zone -fno-asynchronous-unwind-tables -fcf-protection=none \
                -msse2 -Os

.PHONY: all clean test

all: board seed.bin

board: board.c infer_dev.c world_dev.c board.h slf2.h world_abi.h
	$(CC) $(HOST_CFLAGS) -o $@ board.c infer_dev.c world_dev.c

seed.o: seed.c board.h slf2.h
	$(CC) $(GUEST_CFLAGS) -c seed.c -o $@

seed.elf: seed.o layout.ld
	$(LD) -T layout.ld -o $@ seed.o

seed.bin: seed.elf
	$(OBJCOPY) -O binary $< $@

test: all
	python3 -B test_genesis_v5.py

clean:
	rm -f board seed.o seed.elf seed.bin
