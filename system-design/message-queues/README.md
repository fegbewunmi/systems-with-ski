# Message queues: asynchronous processing in distributed systems

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel

## What you will learn

- The difference between synchronous and asynchronous processing.
- The parts of a message queue: producer, message, broker, consumer.
- What an acknowledgement is, and the three delivery guarantees (at-most-once, at-least-once, exactly-once).
- Why a consumer can finish its work and still receive the same message again, and how an idempotent consumer handles it.
- Retry limits and dead-letter queues.
- How to estimate backlog growth, and what backpressure means.
- What RabbitMQ, Amazon SQS, Redis Streams and Apache Kafka each are.

## The idea

A burger truck where one person takes an order, cooks it, and only then takes the next order
is **synchronous**: the line moves at the speed of one grill. Hang a ticket rail, pin each
order to it, and let cooks pull tickets off, and the window is free straight away. That is
**asynchronous processing**, and the rail is a **message queue**.

| In the truck | In software |
| --- | --- |
| the person taking orders | **producer**: creates the work |
| a ticket | **message**: one piece of work |
| the rail | **broker**: the service that holds messages |
| a cook | **consumer**: takes a message and does the work |

A queue does not make the work faster. It stops the work from blocking whoever asked for it,
lets bursts pile up safely, and lets you add consumers.

### When is a message finished?

- **At-most-once.** The broker forgets a message as soon as it hands it over. Fast, but a
  consumer that crashes takes its messages with it.
- **At-least-once.** The consumer must send an **acknowledgement (ack)** when it has finished.
  Until then the broker keeps the message, and gives it to someone else if the consumer
  disappears. Nothing is lost, but a message can be delivered more than once.
- **Exactly-once.** Some systems offer this inside their own boundaries. No broker can
  guarantee that an effect in the outside world (a card charge, an email) happened exactly once.

Brokers implement at-least-once differently. RabbitMQ puts unacknowledged messages back on
the queue when the consumer's channel or connection closes. Amazon SQS hides a received
message for a *visibility timeout* and shows it again if it was not deleted in time.

### The failure to remember

1. A consumer receives a message.
2. It does the work.
3. It crashes before sending the ack.
4. The broker redelivers the message.
5. Another consumer does the work again.

The fix is in the consumer: record which messages have been handled, check before doing the
work, and skip the work if the message was seen before. That is an **idempotent consumer**. The
[idempotency lesson](../idempotency/) covers the idea on its own.

### A queue does not create capacity

```
capacity        = consumers x rate per consumer        3 x 20 = 60 per second
backlog growth  = arrival rate - capacity              100 - 60 = 40 per second
after a minute  = 40 x 60                              2,400 waiting
consumers needed = arrival rate / rate per consumer    100 / 20 = 5
```

If you cannot add capacity, you have to slow the arrivals (limit the queue, reject or delay
new work). That is **backpressure**. And more consumers only help while the consumers are the
bottleneck: if they all write to one database, extra consumers can make things worse.

## The example

`burger_truck.py` runs seven scenarios against a real RabbitMQ broker. Each cook is a separate
process, so a crash is a real crash and the redelivery comes from the broker.

```bash
docker run -d --name rabbit -p 5672:5672 rabbitmq:3-management
pip install pika pytest

python3 burger_truck.py            # all scenarios, about a minute, writes results.json
python3 burger_truck.py crash      # one scenario: sync workers lost crash idempotent deadletter backlog
python3 capacity.py                # the arithmetic, no broker needed
python3 -m pytest -q               # 9 tests (the 5 broker tests are skipped if RabbitMQ is not running)
```

Results from the run used in the video (RabbitMQ 3.12, your timings will differ):

| Scenario | What happened |
| --- | --- |
| `sync` | Cooking 10 orders at the window kept it busy 2.0 s. Publishing the same 10 took 0.008 s. Cooking still took about 2 s. |
| `workers` | 40 tickets, 0.1 s each: one cook 4.9 s, three cooks 1.7 s. The broker split them 14 / 13 / 13. |
| `lost` | Auto-ack (at-most-once). A cook crashed holding order 3. Orders 3, 4 and 5 were never cooked: the broker had already handed all of them over. |
| `crash` | Manual ack (at-least-once). A cook finished order 3 and crashed before the ack. The broker redelivered it. 5 orders, 6 burgers. |
| `idempotent` | Same crash, but cooks check a table of finished orders first. 5 orders, 5 burgers. |
| `deadletter` | Order 4 always fails. After the delivery limit (3) the broker moved it to the dead-letter queue with reason `delivery_limit`. Orders 1, 2, 3 and 5 were cooked. |
| `backlog` | 100 messages/s arriving, cooks at 20/s each. 3 cooks: 407 waiting after 10 s (about 41/s, the sum says 40). 5 cooks: never more than 19 waiting. |

Things worth reading in the code:

- `basic_qos(prefetch_count=1)`: a cook holds one unacknowledged ticket at a time.
- `auto_ack=True` in `lost`: prefetch does not apply, so the broker pushes everything at once.
- The `done` table with a primary key in `cook()`: that is the whole idempotency check.
- The quorum queue arguments in `scenario_deadletter`: `x-delivery-limit` and `x-dead-letter-exchange`.

## Check yourself

1. A consumer finishes its work and crashes before acknowledging. What does the broker do, and what must the consumer be able to cope with?
2. 500 messages arrive every second. Each consumer handles 40 a second and you have 10. How fast does the queue grow, and how many consumers do you need?
3. Why can't a broker give you exactly-once processing of a card payment?

<details><summary>Answers</summary>

1. The broker never saw the ack, so it treats the message as unfinished and delivers it again,
   usually to another consumer. The consumer must tolerate duplicates: check whether the message
   was already handled and skip the work if it was.
2. Capacity is 10 x 40 = 400 a second, so the queue grows by 100 a second (6,000 a minute). You
   need 500 / 40 = 12.5, so 13 consumers, and more than that to clear the backlog that has
   already built up.
3. The payment happens in another system. The broker only knows whether it received an ack. If
   the consumer charges the card and dies before the ack, the broker cannot tell that apart from
   a consumer that died before charging. The payment call itself has to be idempotent.

</details>

## More interview questions

- What is the difference between a queue and a log such as Kafka?
- Messages for the same customer must be handled in order, but you want many consumers. What are your options?
- Where would you store the "already processed" record, and what happens if writing it and doing the work are not atomic?
- Queue depth is flat but the age of the oldest message keeps rising. What could cause that?
- What should happen to messages in a dead-letter queue?
- When is at-most-once delivery the right choice?

## Exercises

1. Change `prefetch_count` to 10 in `cook()` and rerun `workers`. How does the split between cooks change, and why?
2. In `scenario_crash`, make the cook crash *before* cooking instead of after. How many burgers are made? Is the idempotency check still needed?
3. Add a fourth cook to `backlog` and predict the growth rate before you run it.
4. Give the `done` table a second column with a timestamp, and delete entries older than a minute. What new failure does that allow?
5. Replace the fanout dead-letter exchange with a second queue that retries a message after a delay.
