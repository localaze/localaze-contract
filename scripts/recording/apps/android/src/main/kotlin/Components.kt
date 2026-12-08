package com.example.coffeeshop

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

// How the screen looks. No text is chosen here: HomeScreen passes it in.

private val Paper = Color(0xFFFAF7F2)
private val Ink = Color(0xFF1C1917)
private val Subdued = Color(0xFF78716C)
private val Forest = Color(0xFF2F5D46)
private val Clay = Color(0xFFC8642B)
private val ReadyTint = Color(0xFFF3E6D8)
private val Rounded = RoundedCornerShape(14.dp)

@Composable
fun Screen(content: @Composable ColumnScope.() -> Unit) {
    CompositionLocalProvider(LocalContentColor provides Ink) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .background(Paper)
                .safeDrawingPadding()
                .padding(horizontal = 20.dp, vertical = 20.dp),
            verticalArrangement = Arrangement.spacedBy(18.dp),
            content = content,
        )
    }
}

@Composable
fun Title(text: String) {
    Text(text, fontSize = 28.sp, fontWeight = FontWeight.Bold)
}

@Composable
fun Banner(text: String) {
    Text(
        text,
        color = Color.White,
        fontSize = 20.sp,
        fontWeight = FontWeight.SemiBold,
        modifier = Modifier.fillMaxWidth().background(Forest, Rounded).padding(20.dp),
    )
}

@Composable
fun Header(text: String) {
    Text(
        text,
        color = Subdued,
        fontSize = 14.sp,
        fontWeight = FontWeight.SemiBold,
        letterSpacing = 1.2.sp,
        modifier = Modifier.padding(top = 6.dp),
    )
}

data class MenuItem(val name: String, val price: String)

@Composable
fun MenuCard(item: MenuItem) {
    Row(Modifier.fillMaxWidth().background(Color.White, Rounded).padding(20.dp)) {
        Text(item.name, fontSize = 20.sp, fontWeight = FontWeight.Medium, modifier = Modifier.weight(1f))
        Text(item.price, fontSize = 20.sp, fontWeight = FontWeight.Medium, color = Subdued)
    }
}

@Composable
fun ReadyCard(text: String) {
    Text(
        text,
        fontSize = 20.sp,
        fontWeight = FontWeight.SemiBold,
        modifier = Modifier
            .padding(top = 6.dp)
            .fillMaxWidth()
            .background(ReadyTint, Rounded)
            .border(1.5.dp, Clay, Rounded)
            .padding(20.dp),
    )
}

@Composable
fun Muted(text: String) {
    Text(text, fontSize = 18.sp, color = Subdued)
}

@Composable
fun CheckoutButton(title: String) {
    Button(
        onClick = {},
        shape = Rounded,
        colors = ButtonDefaults.buttonColors(containerColor = Clay, contentColor = Color.White),
        contentPadding = PaddingValues(vertical = 18.dp),
        modifier = Modifier.padding(top = 6.dp).fillMaxWidth(),
    ) {
        Text(title, fontSize = 20.sp, fontWeight = FontWeight.SemiBold)
    }
}
