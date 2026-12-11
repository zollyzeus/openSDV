/* tc277.ld — linker script for the CruiseControl vECU on QEMU's KIT_AURIX_TC277_TRB machine.
 *
 * Memory map matches hw/tricore/tc27x_soc.c's tc27x_soc_memmap exactly (verified against both
 * the upstream QEMU source and the installed qemu-system-tricore binary's own `info qtree`/
 * `info mtree`): PFLASH0_C at 0x80000000 (code, read-only), CPU0's DSPR0 at 0x70000000 (data/
 * bss/stack/CSAs). This board model has no UART or any other peripheral — see main.c and
 * run_cc_vecu_tricore.py for how I/O actually happens (GDB-RSP memory read/write, the same
 * mechanism opensdv/targets/vecu.py already uses for MCU/QEMU stimulus elsewhere).
 */
OUTPUT_FORMAT("elf32-tricore")
OUTPUT_ARCH(tricore)
ENTRY(_start)

MEMORY
{
  pflash (rx!p): org = 0x80000000, len = 2M
  dspr   (w!xp): org = 0x70000000, len = 112K
}

__ISTACK_SIZE = DEFINED (__ISTACK_SIZE) ? __ISTACK_SIZE : 256 ;
__USTACK_SIZE = DEFINED (__USTACK_SIZE) ? __USTACK_SIZE : 1K ;
__CSA_BEGIN =  0x70010000 ;
__CSA_SIZE =  8K ;
__CSA_END = __CSA_BEGIN + __CSA_SIZE ;

/* Unused on this board (no testdevice peripheral); crt0's _exit path writes here only if main()
 * ever returns, which it does not. Kept defined purely so the linker has somewhere to point it. */
__TESTDEVICE = 0x70020000 ;

SECTIONS
{
  .text :
  {
    *(.startup_code)
    *(.text)
    . = ALIGN(8);
  } > pflash

  .rodata :
  {
    *(.rodata)
    *(.rodata1)
    . = ALIGN(4) ;
    PROVIDE(__clear_table = .) ;
    LONG(0 + ADDR(.bss));     LONG(SIZEOF(.bss));
    LONG(-1);                 LONG(-1);
    PROVIDE(__copy_table = .) ;
    LONG(LOADADDR(.data));    LONG(0 + ADDR(.data));    LONG(SIZEOF(.data));
    LONG(-1);                 LONG(-1);                 LONG(-1);
    . = ALIGN(8);
  } > pflash

  .data : AT (ADDR(.rodata) + SIZEOF(.rodata))
  {
    . = ALIGN(8) ;
    *(.data)
    *(.data.*)
    . = ALIGN(8) ;
    __ISTACK = . + __ISTACK_SIZE ;
    __USTACK = . + __USTACK_SIZE - 768 ;
  } > dspr

  .bss :
  {
    BSS_BASE = . ;
    *(.bss)
    *(COMMON)
    . = ALIGN(8) ;
  } > dspr

  _. = ASSERT ((__CSA_BEGIN & 0x3f) == 0, "illegal CSA start address") ;
  _. = ASSERT ((__CSA_SIZE & 0x3f) == 0, "illegal CSA size") ;
}
