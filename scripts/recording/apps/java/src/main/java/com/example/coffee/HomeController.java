package com.example.coffee;

import com.example.coffee.localaze.Localaze;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class HomeController {

    private final Localaze localaze;

    public HomeController(Localaze localaze) {
        this.localaze = localaze;
    }

    @GetMapping("/api/v1/home")
    public String home() {
        return String.join("\n",
                localaze.homeGreeting("Sam"),
                localaze.orderReady("Sam", "flat white"),
                localaze.cartItems(2),
                localaze.checkoutCta());
    }
}
