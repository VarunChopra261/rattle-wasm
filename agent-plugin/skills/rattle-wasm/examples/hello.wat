;; Copyright 2026 Varun Chopra
;; SPDX-License-Identifier: Apache-2.0
;; The smallest sample plugin: prints a greeting, and adds two numbers.
(module
  (import "env" "print" (func $print (param i32 i32)))
  (memory (export "memory") 1)
  (data (i32.const 0) "Hello from inside the box!\n")
  (func (export "run") (call $print (i32.const 0) (i32.const 27)))
  (func (export "add") (param i32 i32) (result i32) (i32.add (local.get 0) (local.get 1))))
