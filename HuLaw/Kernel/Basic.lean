/-!
# The kernel: provisions, places, references

Adapted from `UsLaw/Kernel/Basic.lean` of lexifina/lean-us-law (CC0). Everything in `HuLaw` is built on these few
definitions. The generated modules state each law as data (`Sec`, gathered in a `Law`) and every cross-reference the
publisher's markup carries (`Ref`); the theorems beside the data are checked by Lean's kernel with `decide`.

What a theorem here establishes, and what it does not:
* `Ref.ok` theorems: each cross-reference names a provision that exists and is in force in the structure the
  Nemzeti Jogszabálytár publishes (`Ref.ok_sound` turns `Ref.ok` into exactly that, in terms of `Sec.has` and
  `Sec.live`). A reference that fails is not in these lists: it is a fault, with its own theorem.
* Fault theorems prove the fault from that structure (the unit cited does not exist, or is repealed). They do not
  prove that the publisher linked the words right, nor that the parser read the markup right; every fault quotes the
  words, for a reader to check.

A place (`Loc`) carries the position of its subdivision in the section's list, so the kernel checks one entry instead
of searching; `Loc.valid_has` and `Loc.inForce_live` show that the check at the position implies the search.
-/

namespace HuLaw

/-- Status of a provision. `repealed`: the consolidated text carries the designation with no words and a footnote
saying it was repealed (hatályon kívül helyezte). -/
inductive Status where
  | inForce | repealed | unknown
  deriving DecidableEq, Repr, Inhabited

/-- A top-level unit of a law (a § or a cikk, or a unit such as the preamble): its identifier as the publisher gives
it ("CA1" is 1. cikk), its status, and every subdivision below it as a path ("BE2@POA" is (2) bekezdés a) pont) with
its status (a subdivision under one not in force counts as not in force). -/
structure Sec where
  id : String
  status : Status
  subs : List (String × Status)
  deriving Repr, Inhabited

namespace Sec

/-- The subdivision `path` exists ("" is the section itself). -/
def has (s : Sec) (path : String) : Bool :=
  path == "" || s.subs.any (fun x => x.1 == path)

/-- The subdivision `path` exists and is in force. -/
def live (s : Sec) (path : String) : Bool :=
  s.status == .inForce && (path == "" || s.subs.any (fun x => x.1 == path && x.2 == .inForce))

/-- How many subdivisions carry the designation path `path` (two means a duplicate designation). -/
def count (s : Sec) (path : String) : Nat :=
  (s.subs.filter (fun x => x.1 == path)).length

theorem live_has {s : Sec} {p : String} (h : s.live p = true) : s.has p = true := by
  unfold live at h
  unfold has
  simp only [Bool.and_eq_true, Bool.or_eq_true, beq_iff_eq, List.any_eq_true] at h ⊢
  obtain ⟨_, h | ⟨x, hx, hx2⟩⟩ := h
  · exact Or.inl h
  · exact Or.inr ⟨x, hx, hx2.1⟩

end Sec

/-- The entry at position `i` (from 0). -/
def nth : List (String × Status) → Nat → Option (String × Status)
  | [], _ => none
  | x :: _, 0 => some x
  | _ :: xs, n + 1 => nth xs n

theorem nth_mem : ∀ (l : List (String × Status)) (i : Nat) (x : String × Status), nth l i = some x → x ∈ l
  | [], _, _, h => by simp [nth] at h
  | y :: ys, 0, x, h => by
      simp only [nth, Option.some.injEq] at h
      subst h
      exact List.mem_cons.2 (Or.inl rfl)
  | y :: ys, i + 1, x, h => by
      simp only [nth] at h
      exact List.mem_cons.2 (Or.inr (nth_mem ys i x h))

/-- A place in the law: a section, a subdivision path ("" for the section itself), and where that path sits in the
section's list (`none` for the section itself). -/
structure Loc where
  sec : Sec
  path : String
  idx : Option Nat
  deriving Repr, Inhabited

namespace Loc

/-- The place exists: the section itself, or the subdivision found at its position. -/
def valid (l : Loc) : Bool :=
  match l.idx with
  | none => l.path == ""
  | some i =>
    match nth l.sec.subs i with
    | some x => x.1 == l.path
    | none => false

/-- The place exists and is in force. -/
def inForce (l : Loc) : Bool :=
  l.sec.status == .inForce &&
  match l.idx with
  | none => l.path == ""
  | some i =>
    match nth l.sec.subs i with
    | some x => x.1 == l.path && x.2 == .inForce
    | none => false

theorem valid_has {l : Loc} (h : l.valid = true) : l.sec.has l.path = true := by
  obtain ⟨s, p, i⟩ := l
  cases i with
  | none =>
    simp only [valid, beq_iff_eq] at h
    simp [Sec.has, h]
  | some i =>
    simp only [valid] at h
    cases hx : nth s.subs i with
    | none => simp [hx] at h
    | some x =>
      simp only [hx, beq_iff_eq] at h
      simp only [Sec.has, Bool.or_eq_true, List.any_eq_true, beq_iff_eq]
      exact Or.inr ⟨x, nth_mem _ _ _ hx, h⟩

theorem inForce_live {l : Loc} (h : l.inForce = true) : l.sec.live l.path = true := by
  obtain ⟨s, p, i⟩ := l
  simp only [inForce, Bool.and_eq_true] at h
  obtain ⟨hs, h⟩ := h
  cases i with
  | none =>
    simp only [beq_iff_eq] at h
    simp only [Sec.live, Bool.and_eq_true, Bool.or_eq_true, beq_iff_eq] at hs ⊢
    exact ⟨hs, Or.inl h⟩
  | some i =>
    cases hx : nth s.subs i with
    | none => simp [hx] at h
    | some x =>
      simp only [hx, Bool.and_eq_true, beq_iff_eq] at h
      simp only [Sec.live, Bool.and_eq_true, Bool.or_eq_true, List.any_eq_true, beq_iff_eq] at hs ⊢
      exact ⟨hs, Or.inr ⟨x, nth_mem _ _ _ hx, h⟩⟩

end Loc

/-- A cross-reference read from the words of `src` to `dst`. -/
structure Ref where
  src : Loc
  dst : Loc
  deriving Repr, Inhabited

/-- A reference is sound when the citing subdivision exists and the cited one exists and is in force. -/
def Ref.ok (r : Ref) : Bool := r.src.valid && r.dst.inForce

theorem Ref.ok_sound {r : Ref} (h : r.ok = true) :
    r.src.sec.has r.src.path = true ∧ r.dst.sec.live r.dst.path = true := by
  simp only [Ref.ok, Bool.and_eq_true] at h
  exact ⟨Loc.valid_has h.1, Loc.inForce_live h.2⟩

theorem Ref.all_sound {rs : List Ref} (h : rs.all Ref.ok = true) :
    ∀ r ∈ rs, r.src.sec.has r.src.path = true ∧ r.dst.sec.live r.dst.path = true := by
  intro r hr
  exact Ref.ok_sound (List.all_eq_true.1 h r hr)

/-- One law: the publisher's identifier ("2011-4301-02-00"), whether the law as a whole is in force, and its
top-level units, in order. A unit's own status says nothing about the law's: a repealed law's last text still
carries its units as they stood. -/
structure Law where
  id : String
  status : Status
  secs : List Sec
  deriving Repr, Inhabited

/-- A reference whose two ends exist, whatever their status. -/
def Ref.placed (r : Ref) : Bool := r.src.valid && r.dst.valid

/-- No top-level unit of the law has the identifier `id`. -/
def Law.lacks (l : Law) (id : String) : Bool := l.secs.all (fun s => s.id != id)

/-- How many top-level units of the law carry the identifier `id` (two means the identifier is used twice). -/
def Law.count (l : Law) (id : String) : Nat := (l.secs.filter (fun s => s.id == id)).length

end HuLaw
