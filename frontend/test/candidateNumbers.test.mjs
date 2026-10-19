import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { pythonFsum, pythonRound } from "../src/candidateNumbers.js";

const oracle = JSON.parse(readFileSync(new URL("./fixtures/candidate-number-oracle.json", import.meta.url), "utf8"));

function raw64bits(value) {
  const view = new DataView(new ArrayBuffer(8));
  view.setFloat64(0, value, false);
  return view.getBigUint64(0, false).toString(16).padStart(16, "0");
}

test("Python-generated round oracle has the expected synthetic corpus", () => {
  assert.equal(oracle.synthetic_fixture, true);
  assert.equal(oracle.round.length, 430);
});

test("pythonRound matches all backend raw binary64 oracle bits", () => {
  for (const [index, item] of oracle.round.entries()) {
    assert.equal(
      raw64bits(pythonRound(item.value, item.digits)),
      item.expected_bits,
      `round oracle case ${index}, digits=${item.digits}`,
    );
  }
});

test("Python-generated fsum oracle has the expected synthetic corpus", () => {
  assert.equal(oracle.synthetic_fixture, true);
  assert.equal(oracle.fsum.length, 206);
});

test("pythonFsum matches all backend raw binary64 oracle bits", () => {
  for (const [index, item] of oracle.fsum.entries()) {
    assert.equal(raw64bits(pythonFsum(item.values)), item.expected_bits, `fsum oracle case ${index}`);
  }
});

test("rounding handles decimal ties, both precisions, and signed zero", () => {
  assert.equal(raw64bits(pythonRound(28.125)), "403c1eb851eb851f");
  assert.equal(raw64bits(pythonRound(28.125, 6)), "403c200000000000");
  assert.equal(raw64bits(pythonRound(2.675)), "40055c28f5c28f5c");
  assert.equal(raw64bits(pythonRound(-28.125)), "c03c1eb851eb851f");
  assert.equal(raw64bits(pythonRound(-0)), "8000000000000000");
  assert.equal(raw64bits(pythonRound(-Number.MIN_VALUE)), "8000000000000000");
  assert.equal(raw64bits(pythonRound(Number.MAX_VALUE, 6)), "7fefffffffffffff");
  assert.equal(raw64bits(pythonRound(-Number.MAX_VALUE, 2)), "ffefffffffffffff");
});

test("fsum retains cancellation, rounds the exact total once, and handles boundaries", () => {
  assert.equal(raw64bits(pythonFsum([1e16, 1, -1e16])), "3ff0000000000000");
  assert.equal(raw64bits(pythonFsum([0.1, 0.2, 0.3])), "3fe3333333333333");
  assert.equal(raw64bits(pythonFsum([])), "0000000000000000");
  assert.equal(raw64bits(pythonFsum([-0])), "0000000000000000");
  assert.equal(raw64bits(pythonFsum([Number.MIN_VALUE])), "0000000000000001");
  assert.equal(raw64bits(pythonFsum([Number.MIN_VALUE, Number.MIN_VALUE])), "0000000000000002");
  assert.equal(raw64bits(pythonFsum([1, Number.EPSILON / 2])), "3ff0000000000000");
  assert.equal(raw64bits(pythonFsum([1, Number.EPSILON / 2, Number.MIN_VALUE])), "3ff0000000000001");
  assert.equal(raw64bits(pythonFsum([Number.MAX_VALUE])), "7fefffffffffffff");
  assert.throws(() => pythonFsum([Number.MAX_VALUE, Number.MAX_VALUE]), RangeError);
});

test("rounding rejects non-finite and unsupported inputs", () => {
  for (const value of ["1.25", 1n, new Number(1), NaN, Infinity, -Infinity]) {
    assert.throws(() => pythonRound(value), /number|finite/);
  }
  for (const digits of [0, 1, 2.5, "2", 7, NaN, Infinity, null]) {
    assert.throws(() => pythonRound(1.25, digits), RangeError);
  }
});

test("fsum rejects non-arrays, non-finite values, and non-number members", () => {
  for (const values of [null, {}, new Set([1]), "1"]) {
    assert.throws(() => pythonFsum(values), TypeError);
  }
  for (const value of ["1", 1n, NaN, Infinity, -Infinity, undefined]) {
    assert.throws(() => pythonFsum([value]), /number|finite/);
  }
});
