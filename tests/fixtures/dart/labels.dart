void click() {}
void setup({required void Function() click}) {}
void bind() {
  setup(click: click);
  click();
}
