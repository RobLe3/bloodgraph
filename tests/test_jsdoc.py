"""JavaScript type evidence is local to the function and resolved module."""

import unittest
from test_contracts import cli, canonical
import test_inheritance as harness


class JSDoc(unittest.TestCase):
    setUp = harness.Inheritance.setUp
    put = harness.Inheritance.put
    targets = harness.Inheritance.targets

    def test_explicit_cjs_export_and_comment_type(self):
        self.put("remote.js", "class Task { start(){} }\nexports.Task = Task;")
        self.put("wrong.js", "class Task { start(){} }\nexports.Task = Task;")
        self.put(
            "client.js",
            """/**
 * @typedef { import("./remote.js").Task } Work
 */
class Host {
  /** @param {Work} item */
  call(item){item.start()}
  /** @param {Work} entry */
  after(entry){
    const maskInner = (entry) => entry.start()
    entry.start()
  }
  /** @param {Work} item */
  shadow(item){const nested=(item)=>item.start();return nested}
  /** @param {Work} item */
  replace(item){item=other;item.start()}
  /** @param {Work} other */
  unmatched(item){item.start()}
  /** @param {Work|string} item */
  uncertain(item){item.start()}
  /** @param {Work} item */
  mask(item){ { const item = other; item.start() } }
  /** @param {Work} item */
  annotated(item){const inner=()=>item.start();return inner}
}
""",
        )
        cli(self.root, "index")
        for caller in ["call", "inner", "after"]:
            self.assertEqual(
                [x["path"] for x in cli(self.root, "callees", caller)], ["remote.js"]
            )
        for caller in [
            "nested",
            "maskInner",
            "replace",
            "unmatched",
            "uncertain",
            "mask",
        ]:
            self.assertEqual(self.targets(caller), [], caller)
        self.put("remote.js", "class Task { start(){} }")
        cli(self.root, "sync")
        self.assertEqual(self.targets("call"), [])
        self.assertEqual(self.targets("inner"), [])
        before = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(before, canonical(self.root))

    def test_documented_factory_and_named_require(self):
        self.put(
            "tasks.js",
            """class Task { start(){} static stop(){} }
function send(){}
exports.Task=Task;
exports.send=send;
""",
        )
        self.put(
            "main.js",
            """const {Task,send} = require('./tasks.js')
class Box {
  /** @return {Task} */
  create(){return new Task()}
  run(){const value=this.create();value.start()}
  bad(){const value=this.create();value.stop()}
  /** @param {Task} job */
  invoke(job){job.start()}
}
function local(){send()}
function shadow(send){send()}
""",
        )
        cli(self.root, "index")
        self.assertEqual(self.targets("invoke"), ["Task::start"])
        self.assertEqual(self.targets("run"), ["Box::create", "Task::start"])
        self.assertEqual(self.targets("bad"), ["Box::create"])
        self.assertEqual(self.targets("local"), ["send"])
        self.assertEqual(self.targets("shadow"), [])


if __name__ == "__main__":
    unittest.main()
