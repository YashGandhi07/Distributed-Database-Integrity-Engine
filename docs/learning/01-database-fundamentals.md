# 1. Database fundamentals

**Goal:** know what a database promises, and which of those promises this project is about.

A database stores data so that programs can find it again. Think of a warehouse with a clerk: you hand over a box with a
label (a *write*), and later ask for the box with that label (a *read*). You expect four things:

| Promise | Warehouse | Database term |
|---|---|---|
| The box is still there after a power cut | shelves, not the clerk's hands | durability |
| You get it back quickly | an index of shelves | performance |
| You can get it although one clerk is ill | several warehouses | availability |
| The box contains **what you put in** | nobody swapped the content | **integrity** |

IntegrityCore is about the last one. It is the promise people forget, because when it breaks nothing crashes. You simply
get a wrong answer.

## Memory and disk

Memory is fast and forgets everything when the power goes. Disk is slower and remembers. Databases therefore write to
both:

```mermaid
flowchart LR
  W[write k=1] --> L[(commit log on disk)]
  W --> M[table in memory]
  M -- when full --> F[(data file on disk)]
  R[read k=1] --> M
  R --> F
```

A disk is also a physical thing. Bits can flip, a write can be lost, firmware can write a block to the wrong place. So a
database cannot assume that what it reads is what it wrote. It has to *check*.

## In this project

`integritycore/workload.py` is built around this. `Dataset.value(key)` calculates what every key must contain from a seed.
So for any answer the database gives we know whether it is right, without trusting the database.

## Questions

1. Which is worse for a bank: a database that is down for an hour, or one that returns a wrong balance once? Why?
2. Why is it not enough to check a value when it is *written*?
3. Why does `Dataset` calculate values instead of saving a copy of them?

## Exercise

Open `integritycore/workload.py`. In a Python shell, create `Dataset(1, 10)` twice and compare `value(3)`. Then compare
`value(3)` with `corrupt(3, True)`. How many characters differ, and which one sorts higher?

<details><summary>Answers</summary>

1. Usually the wrong balance: an outage is noticed and ends, while a wrong value is acted on and copied to other systems.
2. The damage can happen later, while the data lies on disk.
3. The expected value can never be damaged together with the database, and nothing needs to be stored. It also makes a run
   repeatable from its seed.

Exercise: exactly one character differs. `corrupt(3, True)` sorts higher, `corrupt(3, False)` lower. Lesson 8 shows why
that matters.
</details>
