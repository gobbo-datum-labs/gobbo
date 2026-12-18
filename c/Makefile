# Builds the Rust library and runs the C check against it.
LIB = ../rust/target/release/libgobbo.a

test: test_gobbo
	./test_gobbo

$(LIB): FORCE
	cd ../rust && cargo build --release --locked

FORCE:

test_gobbo: test_gobbo.c gobbo.h $(LIB)
	$(CC) -Wall -Wextra -o $@ test_gobbo.c $(LIB) -lpthread -ldl -lm

clean:
	rm -f test_gobbo

.PHONY: test clean FORCE
