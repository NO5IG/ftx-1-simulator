/* Memory layer for the RX core (replaces GDB's sim/rx/mem.c).

   Sparse 4 KiB pages allocated on first touch, a per-page decode cache, and
   callbacks for the on-chip I/O area 0x00080000-0x000FFFFF.  */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "opcode/rx.h"
#include "mem.h"
#include "cpu.h"

#define NPAGES (1u << (32 - PAGE_BITS))
static unsigned char **pages;
static RX_Opcode_Decoded ***dcache;

typedef unsigned (*rx_io_read_fn) (unsigned addr, int size);
typedef void (*rx_io_write_fn) (unsigned addr, int size, unsigned value);
rx_io_read_fn rx_io_read;
rx_io_write_fn rx_io_write;
unsigned char rx_io_hook[0x80000];           /* per-address flags for 0x80000-0xFFFFF */

unsigned long rx_io_count;                  /* callbacks made so far */
unsigned long rx_mem_changes;               /* stores that changed a byte of memory */
#define IS_IO(a) ((unsigned) (a) - 0x80000u < 0x80000u && rx_io_hook[(unsigned) (a) - 0x80000u] && ++rx_io_count)

void init_mem (void)
{
  unsigned p, i;
  if (!pages)
    {
      pages = calloc (NPAGES, sizeof *pages);
      dcache = calloc (NPAGES, sizeof *dcache);
      return;
    }
  /* A second machine in the same process (a restart after a firmware
     update): start from empty memory, not from what the last one left.  */
  for (p = 0; p < NPAGES; p++)
    if (pages[p])
      {
        memset (pages[p], 0, PAGE_SIZE);
        for (i = 0; i < PAGE_SIZE; i++)
          if (dcache[p][i]) { free (dcache[p][i]); dcache[p][i] = NULL; }
      }
}

static inline unsigned char *page (unsigned long address)
{
  unsigned p = (address & 0xffffffffu) >> PAGE_BITS;
  if (!pages[p])
    {
      pages[p] = calloc (PAGE_SIZE, 1);
      dcache[p] = calloc (PAGE_SIZE, sizeof (RX_Opcode_Decoded *));
    }
  return pages[p];
}

unsigned char *rx_mem_ptr (unsigned long address, enum mem_ptr_action action)
{
  return page (address) + (address & (PAGE_SIZE - 1));
}

RX_Opcode_Decoded **rx_mem_decode_cache (unsigned long address)
{
  page (address);
  return dcache[(address & 0xffffffffu) >> PAGE_BITS] + (address & (PAGE_SIZE - 1));
}

static inline void invalidate (unsigned a)
{
  RX_Opcode_Decoded **d = rx_mem_decode_cache (a);
  if (*d) { free (*d); *d = NULL; }
}

static inline unsigned rd (unsigned a, int n)
{
  unsigned v = 0;
  int i;
  if (IS_IO (a))
    return rx_io_read (a, n);
  for (i = 0; i < n; i++)
    v |= (unsigned) *rx_mem_ptr (a + i, MPA_READING) << (8 * i);
  return v;
}

/* Debug aid: record the last writes that touch a watched RAM range.  */
unsigned rx_watch_lo = 1, rx_watch_hi = 0;
struct rx_watch_hit { unsigned where, addr, size, value; } rx_watch_log[256];
unsigned rx_watch_count;

static inline void wr (unsigned a, int n, unsigned v)
{
  int i;
  if (a <= rx_watch_hi && a + n > rx_watch_lo)
    {
      struct rx_watch_hit *h = &rx_watch_log[rx_watch_count++ & 255];
      h->where = regs.r_pc; h->addr = a; h->size = n; h->value = v;
    }
  if (IS_IO (a))
    { rx_io_write (a, n, v); return; }
  for (i = 0; i < n; i++)
    {
      unsigned char *p = rx_mem_ptr (a + i, MPA_WRITING), b = v >> (8 * i);
      if (*p != b) { *p = b; rx_mem_changes++; }
      if (a + i >= 0xff000000u) { int k; for (k = 0; k <= 8; k++) invalidate (a + i - k); }
    }
}

void mem_put_qi (int address, unsigned char value) { wr (address, 1, value); }
void mem_put_hi (int address, unsigned short value) { wr (address, 2, value); }
void mem_put_psi (int address, unsigned long value) { wr (address, 3, value); }
void mem_put_si (int address, unsigned long value) { wr (address, 4, value); }
unsigned char mem_get_pc (int address) { return *rx_mem_ptr (address, MPA_READING); }
unsigned char mem_get_qi (int address) { return rd (address, 1); }
unsigned short mem_get_hi (int address) { return rd (address, 2); }
unsigned long mem_get_psi (int address) { return rd (address, 3); }
unsigned long mem_get_si (int address) { return rd (address, 4); }

/* Loading bytes (an image, or a patch into a running machine): drop every
   cached decoding that could include one of them.  An instruction is at
   most 8 bytes long, so that reaches back 8 bytes before the first.  */
void mem_put_blk (int address, void *buf, int n)
{
  int i;
  for (i = 0; i < n; i++)
    *rx_mem_ptr (address + i, MPA_WRITING) = ((unsigned char *) buf)[i];
  for (i = -8; i < n; i++)
    invalidate ((unsigned) address + i);
}

void mem_get_blk (int address, void *buf, int n)
{
  int i;
  for (i = 0; i < n; i++)
    ((unsigned char *) buf)[i] = *rx_mem_ptr (address + i, MPA_READING);
}

int sign_ext (int v, int bits)
{
  if (bits < 32)
    {
      v &= (1 << bits) - 1;
      if (v & (1 << (bits - 1)))
        v -= (1 << bits);
    }
  return v;
}

void mem_set_content_type (int address, enum mem_content_type type) {}
void mem_set_content_range (int s, int e, enum mem_content_type type) {}
enum mem_content_type mem_get_content_type (int address) { return MC_DATA; }
void mem_usage_stats (void) {}
unsigned long mem_usage_cycles (void) { return 0; }

/* ---- snapshots ----------------------------------------------------------
   The whole state of the core is the register block and the allocated
   pages.  Exported as: magic, sizeof regs, regs, page count, then for each
   allocated page its number and 4096 bytes.  Importing puts exactly that
   back: pages allocated now but absent from the snapshot are cleared (an
   untouched page reads as zeros), and every cached decoding is dropped.  */
void reset_decoder (void);
#define SNAP_MAGIC 0x31585253u          /* "SRX1" */

long rx_state_size (void)
{
  unsigned p;
  long n = 12 + sizeof regs + 4;
  for (p = 0; p < NPAGES; p++)
    if (pages[p]) n += 4 + PAGE_SIZE;
  return n;
}

long rx_state_export (unsigned char *buf, long max)
{
  unsigned p, count = 0, magic = SNAP_MAGIC, rsize = sizeof regs;
  unsigned char *q = buf, *countp;
  if (rx_state_size () > max) return -1;
  memcpy (q, &magic, 4); q += 4;
  memcpy (q, &rsize, 4); q += 4;
  memcpy (q, &step_result, 4); q += 4;
  memcpy (q, &regs, sizeof regs); q += sizeof regs;
  countp = q; q += 4;
  for (p = 0; p < NPAGES; p++)
    if (pages[p])
      {
        memcpy (q, &p, 4); q += 4;
        memcpy (q, pages[p], PAGE_SIZE); q += PAGE_SIZE;
        count++;
      }
  memcpy (countp, &count, 4);
  return q - buf;
}

int rx_state_import (const unsigned char *buf, long n)
{
  unsigned p, i, count, magic, rsize;
  const unsigned char *q = buf;
  memcpy (&magic, q, 4); q += 4;
  memcpy (&rsize, q, 4); q += 4;
  if (magic != SNAP_MAGIC || rsize != sizeof regs) return -1;
  memcpy (&step_result, q, 4); q += 4;
  memcpy (&regs, q, sizeof regs); q += sizeof regs;
  memcpy (&count, q, 4); q += 4;
  if ((long) (q - buf) + (long) count * (4 + PAGE_SIZE) > n) return -2;
  for (p = 0; p < NPAGES; p++)
    if (pages[p])
      {
        memset (pages[p], 0, PAGE_SIZE);
        for (i = 0; i < PAGE_SIZE; i++)
          if (dcache[p][i]) { free (dcache[p][i]); dcache[p][i] = NULL; }
      }
  for (i = 0; i < count; i++)
    {
      memcpy (&p, q, 4); q += 4;
      memcpy (page ((unsigned long) p << PAGE_BITS), q, PAGE_SIZE); q += PAGE_SIZE;
    }
  reset_decoder ();
  rx_mem_changes++;
  return 0;
}
