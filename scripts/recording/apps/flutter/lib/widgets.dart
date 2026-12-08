import 'package:flutter/material.dart';

// How the screen looks. No text is chosen here: Home passes it in.

const paper = Color(0xFFFAF7F2);
const ink = Color(0xFF1C1917);
const muted = Color(0xFF78716C);
const forest = Color(0xFF2F5D46);
const clay = Color(0xFFC8642B);
const ready = Color(0xFFF3E6D8);

final rounded = BorderRadius.circular(14);

class Screen extends StatelessWidget {
  const Screen(this.children, {super.key});

  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: paper,
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 20, 20, 0),
          child: DefaultTextStyle.merge(
            style: const TextStyle(color: ink),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              spacing: 18,
              children: children,
            ),
          ),
        ),
      ),
    );
  }
}

class Greeting extends StatelessWidget {
  const Greeting(this.text, {super.key});

  final String text;

  @override
  Widget build(BuildContext context) =>
      Text(text, style: const TextStyle(fontSize: 28, fontWeight: FontWeight.w700));
}

class Promo extends StatelessWidget {
  const Promo(this.text, {super.key});

  final String text;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(color: forest, borderRadius: rounded),
      child: Text(
        text,
        style: const TextStyle(color: Colors.white, fontSize: 20, fontWeight: FontWeight.w600),
      ),
    );
  }
}

class SectionHeader extends StatelessWidget {
  const SectionHeader(this.text, {super.key});

  final String text;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(top: 6),
      child: Text(
        text,
        style: const TextStyle(
          color: muted,
          fontSize: 14,
          fontWeight: FontWeight.w600,
          letterSpacing: 1.2,
        ),
      ),
    );
  }
}

class MenuItem {
  const MenuItem(this.name, this.price);

  final String name;
  final String price;
}

class MenuCard extends StatelessWidget {
  const MenuCard(this.item, {super.key});

  final MenuItem item;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(color: Colors.white, borderRadius: rounded),
      child: DefaultTextStyle.merge(
        style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w500),
        child: Row(
          children: [
            Expanded(child: Text(item.name)),
            Text(item.price, style: const TextStyle(color: muted)),
          ],
        ),
      ),
    );
  }
}

class ReadyCard extends StatelessWidget {
  const ReadyCard(this.text, {super.key});

  final String text;

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.only(top: 6),
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        color: ready,
        borderRadius: rounded,
        border: Border.all(color: clay, width: 1.5),
      ),
      child: Text(text, style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w600)),
    );
  }
}

class Muted extends StatelessWidget {
  const Muted(this.text, {super.key});

  final String text;

  @override
  Widget build(BuildContext context) =>
      Text(text, style: const TextStyle(color: muted, fontSize: 18));
}

class CheckoutButton extends StatelessWidget {
  const CheckoutButton(this.title, {super.key});

  final String title;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(top: 6),
      child: FilledButton(
        onPressed: () {},
        style: FilledButton.styleFrom(
          backgroundColor: clay,
          foregroundColor: Colors.white,
          padding: const EdgeInsets.symmetric(vertical: 18),
          shape: RoundedRectangleBorder(borderRadius: rounded),
          textStyle: const TextStyle(fontSize: 20, fontWeight: FontWeight.w600),
        ),
        child: Text(title),
      ),
    );
  }
}
