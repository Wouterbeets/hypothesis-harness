ENTRY(_start)
SECTIONS {
    . = 0x00100000;
    .text.start : { *(.text.start) }
    .text : { *(.text*) }
    .rodata : { *(.rodata*) }
    .data : { *(.data*) }
    .bss : {
        __bss_start = .;
        *(.bss*)
        *(COMMON)
        __bss_end = .;
    }
    /DISCARD/ : { *(.eh_frame*) *(.comment*) *(.note*) }
}
