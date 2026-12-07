## Calibrated F1 vs the best F1 any threshold could reach (diagnostic)

| matcher | held-out families | calibrated F1 | best-possible F1 (uses test labels) |
|---|---|---|---|
| string_only | ice-cream+milk | 0.843 | 0.857 |
| string_only | chips+soft-drink+burgers+cookies | 1.000 | 1.000 |
| string_only | noodles+chocolate+rolls+dessert+juice | 0.898 | 0.962 |
| string_plus_rules | ice-cream+milk | 0.928 | 1.000 |
| string_plus_rules | chips+soft-drink+burgers+cookies | 0.838 | 1.000 |
| string_plus_rules | noodles+chocolate+rolls+dessert+juice | 0.949 | 1.000 |
| minilm | ice-cream+milk | 0.719 | 0.828 |
| minilm | chips+soft-drink+burgers+cookies | 0.806 | 0.984 |
| minilm | noodles+chocolate+rolls+dessert+juice | 0.692 | 0.923 |
| minilm_plus_rules | ice-cream+milk | 0.860 | 1.000 |
| minilm_plus_rules | chips+soft-drink+burgers+cookies | 0.890 | 0.984 |
| minilm_plus_rules | noodles+chocolate+rolls+dessert+juice | 1.000 | 1.000 |

## Errors by kind

Summed over the 3 held-out folds and averaged over the 2 calibrations. Pairs: 100 matches, 157 hard non-matches, 261 easy non-matches.

| matcher | missed matches | false matches on hard negatives | on easy negatives |
|---|---|---|---|
| string_only | 13.5 of 100 | 4.0 of 157 | 0.0 of 261 |
| string_plus_rules | 8.0 of 100 | 12.0 of 157 | 0.0 of 261 |
| minilm | 23.0 of 100 | 31.0 of 157 | 0.0 of 261 |
| minilm_plus_rules | 12.0 of 100 | 5.5 of 157 | 0.0 of 261 |

## string_plus_rules: most confident mistakes

- false_negative on positive, held-out ice-cream+milk, score 0.40
  - Instamart: Amul Vanilla Ice Cream 1 Ltr | -
  - Zomato: Amul Real Vanilla Ice Cream 1000ml Tub | -
- false_negative on positive, held-out ice-cream+milk, score 0.40
  - Zomato: Amul Real Vanilla Ice Cream 1000ml Tub | -
  - Zepto: Amul Vanilla Ice Cream | 1 L
- false_negative on positive, held-out ice-cream+milk, score 0.44
  - Swiggy: Willy Wonka Nerds Ice Cream Tub | 100 ml
  - Zomato: Wonka Nerds Gelato 100ml | -
- false_negative on positive, held-out ice-cream+milk, score 0.44
  - Toing: Willy Wonka Nerds Ice Cream Cup | 100 ml
  - Zomato: Wonka Nerds Gelato 100ml | -
- false_negative on positive, held-out noodles+chocolate+rolls+dessert+juice, score 0.44
  - Swiggy: Maggi 2-Minute Masala Noodles | 70 g
  - Zomato: Maggi Masala Instant Noodles 70gm | -
- false_negative on positive, held-out noodles+chocolate+rolls+dessert+juice, score 0.44
  - Zomato: Maggi Masala Instant Noodles 70gm | -
  - Zepto: Maggi 2-Minute Masala Noodles | 70 g
- false_negative on positive, held-out ice-cream+milk, score 0.50
  - Instamart: Wonka Nerds Ice Cream Cup 100ml | -
  - Zomato: Wonka Nerds Gelato 100ml | -
- false_negative on positive, held-out ice-cream+milk, score 0.50
  - Swiggy: Willy Wonka Nerds Ice Cream Tub | 100 ml
  - Zepto: Willy Wonka Nerds Gelato Cup | 100 ml

## minilm_plus_rules: most confident mistakes

- false_negative on positive, held-out ice-cream+milk, score 0.67
  - Toing: Willy Wonka Nerds Ice Cream Cup | 100 ml
  - Zomato: Wonka Nerds Gelato 100ml | -
- false_negative on positive, held-out ice-cream+milk, score 0.68
  - Swiggy: Willy Wonka Nerds Ice Cream Tub | 100 ml
  - Zomato: Wonka Nerds Gelato 100ml | -
- false_negative on positive, held-out ice-cream+milk, score 0.69
  - Instamart: Amul Vanilla Ice Cream 1 Ltr | -
  - Zomato: Amul Real Vanilla Ice Cream 1000ml Tub | -
- false_negative on positive, held-out chips+soft-drink+burgers+cookies, score 0.71
  - Zomato: Coca Cola Soft Drink 750ml PET | -
  - Zepto: Coca-Cola Original Taste Soft Drink | 750 ml
- false_negative on positive, held-out ice-cream+milk, score 0.72
  - Zomato: Amul Real Vanilla Ice Cream 1000ml Tub | -
  - Zepto: Amul Vanilla Ice Cream | 1 L
- false_positive on hard_negative, held-out chips+soft-drink+burgers+cookies, score 0.75
  - Swiggy: Lays Classic Salted Chips | 52 g
  - Toing: Lays Magic Masala Chips | 52 g
- false_positive on hard_negative, held-out chips+soft-drink+burgers+cookies, score 0.75
  - Swiggy: Lays Magic Masala Chips | 52 g
  - Toing: Lays Classic Salted Chips | 52 g
- false_negative on positive, held-out ice-cream+milk, score 0.74
  - Instamart: Wonka Nerds Ice Cream Cup 100ml | -
  - Zomato: Wonka Nerds Gelato 100ml | -
