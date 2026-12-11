#pragma once

/*
 * Lightweight value animators for automotive HMI.
 *
 * HmiAnim    — exponential ease-out for continuous values (gauge needles, bars).
 *              Each tick: current += (target - current) * tau
 *              tau=0.12 → 12% per tick; settles to <1% residual in ~36 ticks.
 *
 * HmiCardAnim— gear-deck card transition with a brief blank frame.
 *              When the target card changes the animator shows a blank frame for
 *              `blank_duration` ticks, then switches to the new card.
 *              hmi_card_anim_step() returns the card index to render, or -1 for blank.
 */

typedef struct {
    float current;  /* value being rendered right now */
    float target;   /* value to ease toward            */
    float tau;      /* step fraction per tick [0,1]    */
} HmiAnim;

typedef struct {
    int current_card;    /* card index currently on screen */
    int next_card;       /* card waiting behind the blank  */
    int blank_ticks;     /* countdown: >0 means show blank */
    int blank_duration;  /* ticks to hold blank on change  */
} HmiCardAnim;

/* Advance one tick; returns the new current value. */
float hmi_anim_step(HmiAnim *a);

/* Force current == target with no easing (e.g. on init). */
void  hmi_anim_snap(HmiAnim *a);

/*
 * Request a card change.  If the card is already current nothing happens.
 * Otherwise blanks for blank_duration ticks then switches.
 */
void hmi_card_anim_set(HmiCardAnim *a, int card);

/*
 * Advance one tick.
 * Returns the card index to render, or -1 if the blank frame is active.
 */
int  hmi_card_anim_step(HmiCardAnim *a);
