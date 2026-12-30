class Example {
    int choose(int v) { return 1; }
    int choose(String v) { return 2; }
    int byNumber() { return choose(3); }
    int byText() { return choose("x"); }
}
