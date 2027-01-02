open System.Reflection
open System.Reflection.Emit
let opcode =
    typeof<OpCodes>.GetFields(BindingFlags.Public ||| BindingFlags.Static)
    |> Array.map (fun field -> let op = field.GetValue(null) :?> OpCode in (int op.Value &&& 65535, op))
    |> dict
let width (kind:OperandType) =
    match kind with
    | OperandType.InlineNone -> 0
    | OperandType.ShortInlineBrTarget | OperandType.ShortInlineI | OperandType.ShortInlineVar -> 1
    | OperandType.InlineVar -> 2
    | OperandType.InlineI8 | OperandType.InlineR -> 8
    | OperandType.InlineSwitch -> failwith "fixture has unexpected switch"
    | _ -> 4
let asm = Assembly.LoadFrom("Billing.dll")
for t in asm.GetTypes() do
    if t.FullName = "Billing.Cart" || t.FullName = "Billing.Fees" then
        for m in t.GetMethods(BindingFlags.Static ||| BindingFlags.Public ||| BindingFlags.NonPublic ||| BindingFlags.DeclaredOnly) do
            let bytes = m.GetMethodBody().GetILAsByteArray()
            printfn "%s.%s: %s" t.FullName m.Name (System.Convert.ToHexString(bytes))
            let mutable i = 0
            while i < bytes.Length do
                let mutable key = int bytes[i]
                i <- i + 1
                if key = 254 then
                    key <- key * 256 + int bytes[i]
                    i <- i + 1
                let op = opcode[key]
                if op = OpCodes.Call then
                    let called = m.Module.ResolveMethod(System.BitConverter.ToInt32(bytes,i))
                    printfn "  %s.%s" called.DeclaringType.FullName called.Name
                i <- i + width op.OperandType
            if i <> bytes.Length then failwith "invalid stream"
