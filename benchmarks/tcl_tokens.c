// Diagnostic for the two hash-checked Tcl fixtures only. Parse literal
// bodies and command substitutions without creating an interpreter.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <tcl.h>

static int equals(const Tcl_Token *t, const char *s) {
    return t->size == strlen(s) && !memcmp(t->start, s, t->size);
}

static void parse(const char *s, int length, int depth) {
    if (depth > 10) exit(1);
    const char *end = s + length;
    while (s < end) {
        Tcl_Parse p;
        if (Tcl_ParseCommand(NULL, s, end - s, 0, &p) != TCL_OK) exit(2);
        if (!p.numWords) {
            Tcl_FreeParse(&p);
            break;
        }
        Tcl_Token *word = p.tokenPtr;
        printf("%d command %.*s\n", depth, word->size, word->start);
        int proc = equals(word, "proc"), ns = equals(word, "namespace");
        int source = equals(word, "source");
        for (int i = 0; i < p.numWords; i++) {
            if (((proc || source) && i == 1) || (ns && i == 2))
                printf("%d name %.*s\n", depth, word->size, word->start);
            if ((proc || ns) && i == 3 && p.numWords == 4 &&
                word->size >= 2 && *word->start == '{')
                parse(word->start + 1, word->size - 2, depth + 1);
            for (int j = 1; j <= word->numComponents; j++) {
                Tcl_Token *part = word + j;
                if (part->type == TCL_TOKEN_COMMAND && part->size >= 2)
                    parse(part->start + 1, part->size - 2, depth + 1);
                if (part->type == TCL_TOKEN_VARIABLE)
                    printf("%d variable %.*s\n", depth, part->size, part->start);
            }
            word += word->numComponents + 1;
        }
        const char *next = p.commandStart + p.commandSize;
        if (next <= s) exit(3);
        s = next;
        Tcl_FreeParse(&p);
    }
}

int main(int argc, char **argv) {
    Tcl_FindExecutable(argv[0]);
    if (argc > 1) {
        int major, minor, patch, type;
        Tcl_GetVersion(&major, &minor, &patch, &type);
        printf("%d.%d.%d\n", major, minor, patch);
        return 0;
    }
    char text[4096];
    size_t n = fread(text, 1, sizeof(text), stdin);
    if (n == sizeof(text) || ferror(stdin)) return 1;
    parse(text, n, 0);
}
