//! Same-file proof for a field of a typed parameter and a method on
//! the owned result. The ordinary receiver walk owns lexical shadowing.
use super::{children, HashMap, Node};

pub(super) struct Fields<'a> {
    src: &'a str,
    records: HashMap<&'a str, Option<Node<'a>>>,
    methods: HashMap<(&'a str, &'a str), Option<Node<'a>>>,
    traits: HashMap<&'a str, Option<Node<'a>>>,
    implementations: HashMap<&'a str, Vec<Node<'a>>>,
}

impl<'a> Fields<'a> {
    pub fn new(root: Node<'a>, src: &'a str) -> Self {
        let mut this = Self {
            src,
            records: HashMap::new(),
            methods: HashMap::new(),
            traits: HashMap::new(),
            implementations: HashMap::new(),
        };
        if root
            .named_children(&mut root.walk())
            .any(|n| n.kind() == "inner_attribute_item")
        {
            return this;
        }
        let text = |n: Node| &src[n.byte_range()];
        for item in root.named_children(&mut root.walk()) {
            match item.kind() {
                "struct_item" => {
                    let Some(key) = item.child_by_field_name("name") else {
                        continue;
                    };
                    this.records
                        .entry(text(key))
                        .and_modify(|v| *v = None)
                        .or_insert(children::eligible(item).then_some(item));
                }
                "trait_item" => {
                    let Some(key) = item.child_by_field_name("name") else {
                        continue;
                    };
                    this.traits
                        .entry(text(key))
                        .and_modify(|v| *v = None)
                        .or_insert(children::eligible(item).then_some(item));
                }
                "impl_item" => {
                    let Some(owner) = item
                        .child_by_field_name("type")
                        .filter(|t| t.kind() == "type_identifier")
                    else {
                        continue;
                    };
                    if item.child_by_field_name("trait").is_some() {
                        this.implementations
                            .entry(text(owner))
                            .or_default()
                            .push(item);
                        continue;
                    }
                    let Some(body) = item.child_by_field_name("body") else {
                        continue;
                    };
                    for method in body
                        .named_children(&mut body.walk())
                        .filter(|n| n.kind() == "function_item")
                    {
                        let Some(id) = method.child_by_field_name("name") else {
                            continue;
                        };
                        let plain = children::eligible(item) && children::eligible(method);
                        this.methods
                            .entry((text(owner), text(id)))
                            .and_modify(|v| *v = None)
                            .or_insert(plain.then_some(method));
                    }
                }
                _ => (),
            }
        }
        this
    }

    fn text(&self, n: Node) -> &'a str {
        &self.src[n.byte_range()]
    }

    fn field_type(&self, field: Node, bindings: &HashMap<&str, (&str, &str)>) -> Option<&'a str> {
        if field.kind() != "field_expression" {
            return None;
        }
        let base = field.child_by_field_name("value")?;
        let key = self.text(field.child_by_field_name("field")?);
        let &(ty, "rust_receiver") = bindings.get(self.text(base))? else {
            return None;
        };
        let record = self.records.get(ty)?.as_ref()?;
        let body = record.child_by_field_name("body")?;
        let mut cursor = body.walk();
        let mut found = body.named_children(&mut cursor).filter(|n| {
            n.kind() == "field_declaration"
                && n.child_by_field_name("name")
                    .is_some_and(|id| self.text(id) == key)
        });
        let decl = found.next()?;
        if found.next().is_some() || !children::plain(decl) {
            return None;
        }
        let name = decl.child_by_field_name("type")?;
        (name.kind() == "type_identifier").then(|| self.text(name))
    }

    // A concrete receiver may use a trait's default body, but never
    // manufacture one for a signature. An override has its own location.
    fn declared(&self, item: Node<'a>, name: &str) -> Option<Option<Node<'a>>> {
        if !children::eligible(item) || item.child_by_field_name("bounds").is_some() {
            return None;
        }
        let body = item.child_by_field_name("body")?;
        let mut found = None;
        for member in body.named_children(&mut body.walk()) {
            match member.kind() {
                "function_item" | "function_signature_item" => {
                    if self.text(member.child_by_field_name("name")?) == name {
                        if found.is_some() || !children::eligible(member) {
                            return None;
                        }
                        found = Some(member);
                    }
                }
                "macro_invocation" | "inner_attribute_item" => return None,
                _ => (),
            }
        }
        Some(found)
    }

    fn rank(&self, method: Node) -> Option<u8> {
        let params = method.child_by_field_name("parameters")?;
        let recv = params.named_child(0)?;
        if recv.kind() != "self_parameter" {
            return None;
        }
        match self.text(recv) {
            "self" | "mut self" => Some(0),
            "&self" => Some(1),
            "&mut self" => Some(2),
            _ => None,
        }
    }

    fn select(&self, owner: &'a str, call: Node, temporary: bool) -> Option<(&'a str, Node<'a>)> {
        self.records.get(owner)?.as_ref()?;
        let func = call.child_by_field_name("function")?;
        let name = self.text(func.child_by_field_name("field")?);
        // Compare receiver forms before preferring inherent methods. An
        // earlier receiver wins even if a later method has matching arity.
        let mut best = None;
        let mut tied = false;
        if let Some(method) = self.methods.get(&(owner, name)) {
            let method = (*method)?;
            best = Some(((self.rank(method)?, false), owner, method));
        }
        for imp in self.implementations.get(owner).into_iter().flatten() {
            let id = imp.child_by_field_name("trait")?;
            if id.kind() != "type_identifier" {
                return None;
            }
            let contract = self.text(id);
            let decl = (*self.traits.get(contract)?)?;
            let Some(default) = self.declared(decl, name)? else {
                continue;
            };
            let (target, method) = match self.declared(*imp, name)? {
                Some(overridden) => (owner, overridden),
                None if default.kind() == "function_item" => (contract, default),
                None => return None,
            };
            let key = (self.rank(method)?, true);
            match best {
                Some((prior, _, _)) if prior < key => (),
                Some((prior, _, _)) if prior == key => tied = true,
                _ => {
                    best = Some((key, target, method));
                    tied = false;
                }
            }
        }
        let ((rank, _), target, method) = best?;
        if tied
            || (!temporary && rank != 1)
            || method
                .child_by_field_name("parameters")?
                .named_child_count()
                != call.child_by_field_name("arguments")?.named_child_count() + 1
        {
            return None;
        }
        Some((target, method))
    }

    pub fn target(
        &self,
        call: Node,
        recv: Node,
        bindings: &HashMap<&str, (&str, &str)>,
    ) -> Option<(String, usize)> {
        let temporary = recv.kind() == "call_expression";
        let owner = if temporary {
            let f = recv.child_by_field_name("function")?;
            let ty = self.field_type(f.child_by_field_name("value")?, bindings)?;
            let (_, method) = self.select(ty, recv, false)?;
            // An async fn's declared output is not the type of the future.
            if method
                .named_children(&mut method.walk())
                .any(|n| n.kind() == "function_modifiers")
            {
                return None;
            }
            let ret = method.child_by_field_name("return_type")?;
            if ret.kind() != "type_identifier" {
                return None;
            }
            match self.text(ret) {
                "Self" => ty,
                result => result,
            }
        } else {
            self.field_type(recv, bindings)?
        };
        let (owner, method) = self.select(owner, call, temporary)?;
        let name = self.text(method.child_by_field_name("name")?);
        Some((format!("{owner}::{name}"), method.start_position().row + 1))
    }
}
