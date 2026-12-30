#define _POSIX_C_SOURCE 200809L
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define TILE 32

static void naive(size_t n, const double *a, const double *b, double *c) {
    for (size_t i = 0; i < n; i++)
        for (size_t j = 0; j < n; j++) {
            double sum = 0;
            for (size_t k = 0; k < n; k++) sum += a[i * n + k] * b[k * n + j];
            c[i * n + j] = sum;
        }
}

/* The loop order of blocked, without the blocks. */
static void ikj(size_t n, const double *a, const double *b, double *c) {
    for (size_t i = 0; i < n; i++)
        for (size_t k = 0; k < n; k++) {
            double x = a[i * n + k];
            for (size_t j = 0; j < n; j++) c[i * n + j] += x * b[k * n + j];
        }
}

static void blocked(size_t n, const double *a, const double *b, double *c) {
    for (size_t ii = 0; ii < n; ii += TILE)
        for (size_t kk = 0; kk < n; kk += TILE)
            for (size_t i = ii; i < ii + TILE && i < n; i++)
                for (size_t k = kk; k < kk + TILE && k < n; k++) {
                    double x = a[i * n + k];
                    for (size_t j = 0; j < n; j++) c[i * n + j] += x * b[k * n + j];
                }
}

int main(int argc, char **argv) {
    if (argc != 3) return 1;
    size_t n = strtoul(argv[2], NULL, 10);
    double *a = calloc(n * n, sizeof *a), *b = calloc(n * n, sizeof *b);
    double *c = calloc(n * n, sizeof *c);
    if (!n || !a || !b || !c) return 1;
    for (size_t i = 0; i < n * n; i++) {
        a[i] = (double)(i % 7);
        b[i] = (double)(i % 5);
    }

    struct timespec start, end;
    clock_gettime(CLOCK_MONOTONIC, &start);
    if (strcmp(argv[1], "naive") == 0)
        naive(n, a, b, c);
    else if (strcmp(argv[1], "ikj") == 0)
        ikj(n, a, b, c);
    else if (strcmp(argv[1], "blocked") == 0)
        blocked(n, a, b, c);
    else
        return 1;
    clock_gettime(CLOCK_MONOTONIC, &end);

    double sum = 0; /* use the result, so the compiler can't remove the work */
    for (size_t i = 0; i < n * n; i++) sum += c[i];
    printf("checksum %.0f\n", sum);
    printf("time_ns %.0f\n", (double)(end.tv_sec - start.tv_sec) * 1e9 +
                                 (double)(end.tv_nsec - start.tv_nsec));
    free(a);
    free(b);
    free(c);
}
