#ifndef HW_BOARD_H
#define HW_BOARD_H

#include "interpreter.h"

extern const hw_ops_t hw_board_ops;

/* Enables the DWT cycle counter used for the latency measurement. */
void hw_board_init(void);

#endif /* HW_BOARD_H */
