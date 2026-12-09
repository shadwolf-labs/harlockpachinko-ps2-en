/*
 * vag2wav: converts Sony VAG sound files (PS2) to WAV. Game-independent.
 *
 * Usage:  vag2wav INDIR OUTDIR
 *   Walks INDIR and its sub-folders; every *.VAG becomes OUTDIR/<same
 *   path>.wav. Input is only read; keep OUTDIR under out/ (game assets).
 */
#include <dirent.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

#include "ps2/vag.h"
#include "wav_write.h"

#ifdef _WIN32
#include <direct.h>
#define make_dir(p) _mkdir(p)
#else
#define make_dir(p) mkdir(p, 0777)
#endif

static int converted, failed;
static double seconds;

static uint8_t *read_file(const char *path, size_t *size)
{
    FILE *f = fopen(path, "rb");
    if (!f)
        return NULL;
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    uint8_t *buf = malloc(n > 0 ? (size_t)n : 1);
    if (buf && fread(buf, 1, (size_t)n, f) != (size_t)n) {
        free(buf);
        buf = NULL;
    }
    fclose(f);
    *size = (size_t)n;
    return buf;
}

static int ends_with_vag(const char *name)
{
    size_t n = strlen(name);
    if (n < 4)
        return 0;
    const char *e = name + n - 4;
    return e[0] == '.' && (e[1] | 32) == 'v' && (e[2] | 32) == 'a' && (e[3] | 32) == 'g';
}

static void convert_one(const char *in, const char *out)
{
    size_t size;
    uint8_t *file = read_file(in, &size);
    VagInfo info;
    const char *why = "could not read the file";
    if (!file || vag_parse(file, size, &info, &why) != 0) {
        fprintf(stderr, "FAILED %s: %s\n", in, why);
        failed++;
        free(file);
        return;
    }
    int16_t *pcm = malloc(info.samples * sizeof(int16_t) + 1);
    vag_decode(file, &info, pcm);
    if (wav_write(out, pcm, info.samples, 1, info.sample_rate) != 0) {
        fprintf(stderr, "FAILED %s: could not write %s\n", in, out);
        failed++;
    } else {
        converted++;
        seconds += (double)info.samples / info.sample_rate;
    }
    free(pcm);
    free(file);
}

static void walk(const char *indir, const char *outdir)
{
    DIR *dir = opendir(indir);
    if (!dir)
        return;
    make_dir(outdir);
    struct dirent *de;
    while ((de = readdir(dir)) != NULL) {
        if (strcmp(de->d_name, ".") == 0 || strcmp(de->d_name, "..") == 0)
            continue;
        char in[1024], out[1024];
        snprintf(in, sizeof in, "%s/%s", indir, de->d_name);
        struct stat st;
        if (stat(in, &st) != 0)
            continue;
        if (S_ISDIR(st.st_mode)) {
            snprintf(out, sizeof out, "%s/%s", outdir, de->d_name);
            walk(in, out);
        } else if (ends_with_vag(de->d_name)) {
            snprintf(out, sizeof out, "%s/%.*s.wav", outdir, (int)(strlen(de->d_name) - 4), de->d_name);
            convert_one(in, out);
        }
    }
    closedir(dir);
}

int main(int argc, char **argv)
{
    if (argc != 3) {
        fprintf(stderr, "Usage: vag2wav INDIR OUTDIR\n");
        return 2;
    }
    walk(argv[1], argv[2]);
    printf("Converted %d VAG files (%.1f minutes of sound); %d failed.\n", converted, seconds / 60.0, failed);
    return failed ? 1 : 0;
}
